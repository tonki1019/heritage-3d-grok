"""MakerWorld package + upload: freeze source bytes, never fake a published listing."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from heritage_convert.ingest import sha256_file
from heritage_convert.makerworld import (
    UploadType,
    build_listing_package,
    run_makerworld_upload,
    upload_listing,
)
from tests.conftest import ROOT, SCRATCH, write_cube_stl


def test_package_contains_identical_drawing_and_listing_fields(tmp_path: Path) -> None:
    src = write_cube_stl(tmp_path / "tool.3mf")
    before = sha256_file(src)
    before_bytes = src.read_bytes()
    pkg = build_listing_package(
        src,
        tmp_path / "pkg",
        title="Heritage desk stand",
        description="Socket stand; original mesh unmodified.",
        upload_type=UploadType.REMIX,
    )
    assert sha256_file(src) == before
    assert src.read_bytes() == before_bytes
    assert pkg.drawing_sha256 == before
    assert sha256_file(pkg.drawing_path) == before
    listing = json.loads(pkg.listing_path.read_text(encoding="utf-8"))
    assert listing["title"] == "Heritage desk stand"
    assert listing["description"]
    assert listing["upload_type"] == "remix"
    (SCRATCH / "mw_package.log").write_text(
        "\n".join(
            [
                f"source={src}",
                f"sha256={before}",
                f"package={pkg.package_dir}",
                f"upload_type={listing['upload_type']}",
                f"title={listing['title']}",
                "PASS",
            ]
        ),
        encoding="utf-8",
    )


def test_package_includes_print_photos(tmp_path: Path) -> None:
    src = write_cube_stl(tmp_path / "tool.stl")
    photo = tmp_path / "print.jpg"
    photo.write_bytes(b"\xff\xd8\xff" + b"0" * 80)
    before = sha256_file(src)
    pkg = build_listing_package(
        src,
        tmp_path / "pkg-photos",
        title="Stand with photo",
        description="Includes a real print photo.",
        upload_type=UploadType.REMIX,
        photos=[photo],
    )
    assert sha256_file(src) == before
    listing = json.loads(pkg.listing_path.read_text(encoding="utf-8"))
    assert listing["photos"]
    assert pkg.photo_paths
    assert pkg.photo_paths[0].is_file()


def test_chrome_session_without_cdp_is_not_success(tmp_path: Path) -> None:
    from heritage_convert.makerworld_chrome import upload_via_chrome_session

    src = write_cube_stl(tmp_path / "tool.stl")
    pkg = build_listing_package(
        src,
        tmp_path / "pkg-chrome",
        title="Chrome session test",
        description="Must not fake a Chrome upload.",
        upload_type=UploadType.ORIGINAL,
    )
    result = upload_via_chrome_session(pkg, cdp_url="http://127.0.0.1:1")
    assert result.ok is False
    assert result.status in {"no_chrome_session", "unauthenticated", "error"}
    assert not result.listing_url
    (SCRATCH / "mw_chrome_nocdp.log").write_text(
        f"ok={result.ok}\nstatus={result.status}\nbody={(result.body or '')[:400]}\nPASS\n",
        encoding="utf-8",
    )


def test_upload_without_credentials_is_not_success(tmp_path: Path) -> None:
    src = write_cube_stl(tmp_path / "tool.stl")
    before = sha256_file(src)
    pkg = build_listing_package(
        src,
        tmp_path / "pkg",
        title="Unauth test",
        description="Must not fake publish.",
        upload_type=UploadType.ORIGINAL,
    )
    result = upload_listing(pkg, token="")
    assert result.ok is False
    assert not result.listing_url
    assert not result.design_id
    assert result.status in {"unauthenticated", "rejected", "error"}
    assert sha256_file(src) == before
    (SCRATCH / "mw_upload_unauthenticated.log").write_text(
        "\n".join(
            [
                f"ok={result.ok}",
                f"status={result.status}",
                f"http_status={result.http_status}",
                f"body_head={(result.body or '')[:800]}",
                "PASS",
            ]
        ),
        encoding="utf-8",
    )


def _run_cli(drawing: Path, out_dir: Path, log_path: Path) -> dict:
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "upload_makerworld.py"),
            str(drawing),
            "--title",
            "Heritage practical stand",
            "--description",
            "Unmodified original mesh plus a socket stand.",
            "--type",
            "remix",
            "--out",
            str(out_dir),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    log_path.write_text(proc.stdout + "\n--- stderr ---\n" + (proc.stderr or ""), encoding="utf-8")
    assert proc.stdout.strip(), proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert payload["status"] == "unauthenticated"
    assert payload["source_unchanged"] is True
    assert payload["drawing_sha256"]
    assert not payload.get("listing_url")
    return payload


def test_cli_launch_twice_is_consistent(tmp_path: Path) -> None:
    src = write_cube_stl(tmp_path / "launch.stl")
    before = sha256_file(src)
    first = _run_cli(src, tmp_path / "pkg1", SCRATCH / "mw_launch_1.log")
    second = _run_cli(src, tmp_path / "pkg2", SCRATCH / "mw_launch_2.log")
    assert sha256_file(src) == before
    assert first["status"] == second["status"] == "unauthenticated"
    assert first["ok"] is False and second["ok"] is False


def test_heritage_converted_drawing_package(tmp_path: Path) -> None:
    workspace = ROOT.parent
    candidates = [
        workspace / "석가모니_바닥평탄화.3mf",
        ROOT / "data" / "jobs" / "30a71af519034e078f425792b3e28668" / "converted" / "practical_tool.3mf",
    ]
    src = next((p for p in candidates if p.is_file()), None)
    if src is None:
        src = write_cube_stl(tmp_path / "fallback.3mf")
    originals = [
        workspace / "석가모니.3mf",
        workspace / "throne_official_original_geometry_bambu_project.3mf",
    ]
    original_hashes = {p: sha256_file(p) for p in originals if p.is_file()}
    before = sha256_file(src)
    package, result = run_makerworld_upload(
        src,
        tmp_path / "mw_heritage",
        title="석가모니 원형보존 실용 스탠드",
        description="원본 불상 메시는 수정하지 않고 소켓 스탠드만 추가했습니다.",
        upload_type=UploadType.REMIX,
        token="",
    )
    assert sha256_file(src) == before == package.drawing_sha256
    for path, digest in original_hashes.items():
        assert sha256_file(path) == digest
    assert result.ok is False
    (SCRATCH / "mw_heritage.log").write_text(
        "\n".join(
            [
                f"source={src}",
                f"sha256={before}",
                f"package={package.package_dir}",
                f"ok={result.ok}",
                f"status={result.status}",
                f"http_status={result.http_status}",
                "PASS",
            ]
        ),
        encoding="utf-8",
    )
