"""Assemble a MakerWorld listing package and attempt a real platform upload."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from heritage_convert.ingest import sha256_file

MAKERWORLD_UPLOAD_URL = "https://api.bambulab.com/v1/design-service/draft"
MAKERWORLD_SITE_UPLOAD_URL = "https://makerworld.com/api/v1/design-service/draft"
UPLOAD_ENDPOINTS = (MAKERWORLD_UPLOAD_URL, MAKERWORLD_SITE_UPLOAD_URL)


class UploadType(str, Enum):
    ORIGINAL = "original"
    REMIX = "remix"


@dataclass
class ListingPackage:
    package_dir: Path
    drawing_path: Path
    listing_path: Path
    drawing_sha256: str
    title: str
    description: str
    upload_type: str
    photo_paths: list[Path] = field(default_factory=list)


@dataclass
class UploadResult:
    ok: bool
    status: str
    http_status: int | None
    body: str
    listing_url: str | None = None
    design_id: str | None = None
    endpoint: str | None = None


def _normalize_upload_type(value: str | UploadType) -> str:
    text = value.value if isinstance(value, UploadType) else str(value)
    text = text.strip().lower()
    if text in {"original", "remix"}:
        return text
    raise ValueError("upload_type must be original or remix")


def build_listing_package(
    source: Path,
    dest_dir: Path,
    *,
    title: str,
    description: str,
    upload_type: str | UploadType = UploadType.REMIX,
    license_name: str = "Standard Digital File License",
    category: str = "3D Printer Accessories",
    photos: list[Path] | None = None,
) -> ListingPackage:
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(source)
    suffix = source.suffix.lower()
    if suffix not in {".3mf", ".stl"}:
        raise ValueError("MakerWorld package accepts .3mf or .stl")
    title = title.strip()
    description = description.strip()
    if not title or not description:
        raise ValueError("title and description are required")
    kind = _normalize_upload_type(upload_type)
    data = source.read_bytes()
    digest = sha256_file(source)
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    drawing = dest_dir / source.name
    if drawing.resolve() == source.resolve():
        raise ValueError("package destination must not be the source path")
    drawing.write_bytes(data)
    if sha256_file(drawing) != digest or sha256_file(source) != digest:
        raise RuntimeError("drawing copy hash mismatch")
    listing = {
        "title": title,
        "description": description,
        "upload_type": kind,
        "license": license_name,
        "category": category,
        "drawing_filename": source.name,
        "drawing_sha256": digest,
        "platform": "makerworld",
        "notes": (
            "Heritage original mesh is unmodified. Practical stand is a separate part. "
            "MakerWorld listing still needs the designer’s print photos before publish."
        ),
    }
    copied_photos: list[Path] = []
    photo_records: list[dict] = []
    photo_dir = dest_dir / "photos"
    for photo in photos or []:
        photo = Path(photo)
        if not photo.is_file():
            raise FileNotFoundError(photo)
        if photo.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
            raise ValueError(f"unsupported photo type: {photo.suffix}")
        photo_dir.mkdir(parents=True, exist_ok=True)
        dest_photo = photo_dir / photo.name
        dest_photo.write_bytes(photo.read_bytes())
        copied_photos.append(dest_photo)
        photo_records.append({"filename": photo.name, "sha256": sha256_file(dest_photo)})
    listing["photos"] = photo_records
    listing_path = dest_dir / "listing.json"
    listing_path.write_text(json.dumps(listing, ensure_ascii=False, indent=2), encoding="utf-8")
    if sha256_file(source) != digest:
        raise RuntimeError("source drawing was mutated while building package")
    return ListingPackage(
        package_dir=dest_dir,
        drawing_path=drawing,
        listing_path=listing_path,
        drawing_sha256=digest,
        title=title,
        description=description,
        upload_type=kind,
        photo_paths=copied_photos,
    )


def resolve_makerworld_token(explicit: str | None = None) -> str | None:
    if explicit is not None:
        return explicit.strip() or None
    for key in ("MAKERWORLD_TOKEN", "BAMBU_ACCESS_TOKEN", "BAMBU_NETWORK_TOKEN"):
        value = (os.environ.get(key) or "").strip()
        if value:
            return value
    return None


def _extract_design_id(payload: object) -> str | None:
    if isinstance(payload, dict):
        for key in ("designId", "design_id", "id", "draftId", "draft_id", "modelId", "model_id"):
            value = payload.get(key)
            if value not in (None, "", 0):
                return str(value)
        for nested in payload.values():
            found = _extract_design_id(nested)
            if found:
                return found
    if isinstance(payload, list):
        for item in payload:
            found = _extract_design_id(item)
            if found:
                return found
    return None


def _post_multipart(url: str, package: ListingPackage, token: str | None, timeout: int = 45) -> tuple[int, str]:
    boundary = "----HeritageMakerWorldBoundary7f3a"
    drawing = package.drawing_path.read_bytes()
    listing = package.listing_path.read_bytes()
    fields = {
        "title": package.title,
        "description": package.description,
        "uploadType": package.upload_type,
        "upload_type": package.upload_type,
        "name": package.title,
    }
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode())
        chunks.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        chunks.append(value.encode("utf-8"))
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}\r\n".encode())
    chunks.append(
        f'Content-Disposition: form-data; name="file"; filename="{package.drawing_path.name}"\r\n'.encode()
    )
    chunks.append(b"Content-Type: application/octet-stream\r\n\r\n")
    chunks.append(drawing)
    chunks.append(b"\r\n")
    chunks.append(f"--{boundary}\r\n".encode())
    chunks.append(b'Content-Disposition: form-data; name="listing"; filename="listing.json"\r\n')
    chunks.append(b"Content-Type: application/json\r\n\r\n")
    chunks.append(listing)
    chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    body = b"".join(chunks)
    headers = {
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Accept": "application/json, text/plain, */*",
        "User-Agent": "heritage-site-makerworld-uploader/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url, data=body, headers=headers, method="POST")
    try:
        with urlopen(request, timeout=timeout) as resp:
            return int(resp.status), resp.read().decode("utf-8", errors="replace")
    except HTTPError as exc:
        body_text = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        return int(exc.code), body_text
    except (URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", None)
        return 0, str(reason if reason else exc)


def upload_listing(package: ListingPackage, token: str | None = None, timeout: int = 20) -> UploadResult:
    token = resolve_makerworld_token(token)
    last_status = 0
    last_body = ""
    last_url = UPLOAD_ENDPOINTS[0]
    for url in UPLOAD_ENDPOINTS:
        last_url = url
        last_status, last_body = _post_multipart(url, package, token, timeout=timeout)
        if 200 <= last_status < 300:
            payload: object
            try:
                payload = json.loads(last_body) if last_body.strip() else {}
            except json.JSONDecodeError:
                payload = {"raw": last_body}
            design_id = _extract_design_id(payload)
            if design_id:
                listing_url = f"https://makerworld.com/en/models/{design_id}"
                return UploadResult(
                    ok=True,
                    status="draft_or_created",
                    http_status=last_status,
                    body=last_body,
                    listing_url=listing_url,
                    design_id=design_id,
                    endpoint=url,
                )
            return UploadResult(
                ok=False,
                status="rejected",
                http_status=last_status,
                body=last_body,
                endpoint=url,
            )
        if last_status in {401, 403} or (not token and last_status == 0):
            return UploadResult(
                ok=False,
                status="unauthenticated",
                http_status=last_status or None,
                body=last_body,
                endpoint=url,
            )
    status = "unauthenticated" if last_status in {0, 401, 403} else "error"
    if not token:
        status = "unauthenticated"
    return UploadResult(
        ok=False,
        status=status,
        http_status=last_status or None,
        body=last_body,
        endpoint=last_url,
    )


def run_makerworld_upload(
    source: Path,
    dest_dir: Path,
    *,
    title: str,
    description: str,
    upload_type: str | UploadType = UploadType.REMIX,
    token: str | None = None,
    photos: list[Path] | None = None,
    use_chrome: bool = False,
    cdp_url: str | None = None,
) -> tuple[ListingPackage, UploadResult]:
    source = Path(source)
    before = sha256_file(source)
    package = build_listing_package(
        source,
        dest_dir,
        title=title,
        description=description,
        upload_type=upload_type,
        photos=photos,
    )
    result: UploadResult
    if use_chrome:
        from heritage_convert.makerworld_chrome import upload_via_chrome_session

        result = upload_via_chrome_session(package, cdp_url=cdp_url)
        if not result.ok and token is not None:
            http_result = upload_listing(package, token=token)
            if http_result.ok:
                result = http_result
    else:
        result = upload_listing(package, token=token)
    if sha256_file(source) != before:
        raise RuntimeError("source drawing was mutated during MakerWorld upload")
    return package, result
