"""Upload a MakerWorld listing through a logged-in local Chrome tab (CDP)."""
from __future__ import annotations

import json
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from heritage_convert.makerworld import ListingPackage, UploadResult

DEFAULT_CDP_CANDIDATES = (
    "http://127.0.0.1:9222",
    "http://127.0.0.1:9229",
    "http://localhost:9222",
)
UPLOAD_URLS = (
    "https://makerworld.com/en/my/models/upload",
    "https://makerworld.com/en/upload",
    "https://makerworld.com/upload",
    "https://makerworld.com/en/studio/upload",
)


def discover_cdp_url(explicit: str | None = None) -> str | None:
    candidates = [explicit] if explicit else list(DEFAULT_CDP_CANDIDATES)
    for url in candidates:
        if not url:
            continue
        try:
            with urlopen(url.rstrip("/") + "/json/version", timeout=2) as resp:
                payload = json.loads(resp.read().decode("utf-8", errors="replace"))
            if payload.get("webSocketDebuggerUrl") or payload.get("Browser"):
                return url
        except (URLError, TimeoutError, OSError, json.JSONDecodeError):
            continue
    return None


def _logged_in(page) -> bool:
    url = (page.url or "").lower()
    if "login" in url or "sign-in" in url or "account/login" in url:
        return False
    body = ""
    try:
        body = page.inner_text("body")
    except Exception:
        return False
    needles = ("log in", "sign in", "로그인")
    positives = ("upload", "업로드", "create", "my models", "publish", "draft")
    lowered = body.lower()
    if any(n in lowered for n in needles) and not any(p in lowered for p in positives):
        return False
    return True


def _set_files(page, paths: list[Path]) -> int:
    existing = page.locator("input[type=file]")
    count = existing.count()
    attached = 0
    for index in range(count):
        box = existing.nth(index)
        try:
            box.set_input_files([str(p) for p in paths])
            attached += 1
        except Exception:
            try:
                box.set_input_files(str(paths[0]))
                attached += 1
            except Exception:
                continue
    return attached


def upload_via_chrome_session(
    package: ListingPackage,
    *,
    cdp_url: str | None = None,
) -> UploadResult:
    endpoint = discover_cdp_url(cdp_url)
    if not endpoint:
        return UploadResult(
            ok=False,
            status="no_chrome_session",
            http_status=None,
            body=(
                "Logged-in Chrome was not reachable over CDP. "
                "Start Chrome with remote debugging "
                "(chrome://inspect → Allow remote debugging) and retry."
            ),
            endpoint=None,
        )
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        return UploadResult(
            ok=False,
            status="error",
            http_status=None,
            body=f"Playwright unavailable: {exc}",
            endpoint=endpoint,
        )

    notes: list[str] = [f"cdp={endpoint}"]
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.connect_over_cdp(endpoint)
        except Exception as exc:
            return UploadResult(
                ok=False,
                status="no_chrome_session",
                http_status=None,
                body=str(exc),
                endpoint=endpoint,
            )
        context = browser.contexts[0] if browser.contexts else None
        if context is None:
            return UploadResult(
                ok=False,
                status="no_chrome_session",
                http_status=None,
                body="Chrome CDP connected but no browser context/session was found.",
                endpoint=endpoint,
            )
        page = context.new_page()
        last_url = UPLOAD_URLS[0]
        try:
            for url in UPLOAD_URLS:
                last_url = url
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(1500)
                if _logged_in(page):
                    notes.append(f"opened {url}")
                    break
            else:
                return UploadResult(
                    ok=False,
                    status="unauthenticated",
                    http_status=None,
                    body="Chrome opened MakerWorld but the tab is not logged in. " + " | ".join(notes),
                    endpoint=last_url,
                )

            body_text = page.inner_text("body")
            if package.upload_type == "remix":
                for label in ("Remix", "remix", "二次创作", "리믹스"):
                    loc = page.get_by_text(label, exact=False)
                    if loc.count():
                        try:
                            loc.first.click(timeout=2000)
                            notes.append(f"clicked {label}")
                            break
                        except Exception:
                            continue
            else:
                for label in ("Original", "original", "原创", "오리지널"):
                    loc = page.get_by_text(label, exact=False)
                    if loc.count():
                        try:
                            loc.first.click(timeout=2000)
                            notes.append(f"clicked {label}")
                            break
                        except Exception:
                            continue

            files = [package.drawing_path, *package.photo_paths]
            attached = _set_files(page, files)
            notes.append(f"file_inputs={attached}")
            if attached == 0:
                return UploadResult(
                    ok=False,
                    status="error",
                    http_status=None,
                    body="Logged in, but no file input was found on the MakerWorld upload page. "
                    + " | ".join(notes)
                    + f" url={page.url}",
                    endpoint=page.url,
                )

            for selector in ('input[name="title"]', 'input[placeholder*="name" i]', 'input[placeholder*="Name"]'):
                loc = page.locator(selector)
                if loc.count():
                    try:
                        loc.first.fill(package.title)
                        notes.append("filled title")
                        break
                    except Exception:
                        continue
            for selector in ("textarea", 'textarea[name="description"]'):
                loc = page.locator(selector)
                if loc.count():
                    try:
                        loc.first.fill(package.description)
                        notes.append("filled description")
                        break
                    except Exception:
                        continue

            submitted = False
            for label in ("Next", "Publish", "Create", "Save", "다음", "게시", "업로드"):
                loc = page.get_by_role("button", name=label)
                if loc.count() == 0:
                    loc = page.get_by_text(label, exact=False)
                if loc.count():
                    try:
                        loc.first.click(timeout=3000)
                        submitted = True
                        notes.append(f"clicked {label}")
                        page.wait_for_timeout(2500)
                        break
                    except Exception:
                        continue

            page.wait_for_timeout(2000)
            current = page.url
            body_text = page.inner_text("body")
            notes.append(f"final_url={current}")
            if any(key in current.lower() for key in ("/models/", "/model/", "designId", "draft")) and "login" not in current.lower():
                design_id = None
                for part in current.replace("?", "/").split("/"):
                    if part.isdigit() and len(part) >= 5:
                        design_id = part
                        break
                return UploadResult(
                    ok=True,
                    status="draft_or_created",
                    http_status=200,
                    body="\n".join(notes),
                    listing_url=current,
                    design_id=design_id,
                    endpoint=current,
                )
            if submitted and "error" not in body_text.lower()[:400]:
                return UploadResult(
                    ok=False,
                    status="rejected",
                    http_status=None,
                    body="Upload form was submitted from the logged-in Chrome tab, "
                    "but MakerWorld did not return a listing URL. "
                    + " | ".join(notes),
                    endpoint=current,
                )
            return UploadResult(
                ok=False,
                status="rejected",
                http_status=None,
                body="Logged-in Chrome reached MakerWorld, but the listing was not created. "
                + " | ".join(notes),
                endpoint=current,
            )
        except Exception as exc:
            return UploadResult(
                ok=False,
                status="error",
                http_status=None,
                body=str(exc) + " | " + " | ".join(notes),
                endpoint=last_url,
            )
        finally:
            try:
                page.close()
            except Exception:
                pass
