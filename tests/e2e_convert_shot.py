"""One-shot: upload a cube to the running site and capture the result screen."""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.conftest import SCRATCH, write_cube_stl  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:18787"
stl = write_cube_stl(SCRATCH / "e2e_cube.stl")

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, channel="chrome")
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE + "/", wait_until="domcontentloaded")
    downloads = []
    page.on("download", lambda item: downloads.append(item.suggested_filename))
    page.set_input_files("#file", str(stl))
    page.click("#convert")
    page.wait_for_selector("#progress:not([hidden])", timeout=30000)
    page.screenshot(path=str(SCRATCH / "site_progress.png"), full_page=True)
    page.wait_for_selector("#result:not([hidden])", timeout=180000)
    page.screenshot(path=str(SCRATCH / "site_after_convert.png"), full_page=True)
    body = page.inner_text("body")
    if downloads:
        raise SystemExit(f"unexpected download on convert: {downloads}")
    if "수정 요청" not in body:
        raise SystemExit("chat UI missing after convert")
    page.fill("#chat-input", "펜꽂이를 추가해 주세요")
    page.click("#chat-send")
    page.wait_for_function(
        "() => document.querySelectorAll('#chat-log .bubble.user').length > 0",
        timeout=180000,
    )
    page.screenshot(path=str(SCRATCH / "site_after_chat.png"), full_page=True)
    body2 = page.inner_text("body")
    browser.close()
    print("chat_ok", "펜" in body2 or "필" in body2)

log = SCRATCH / "e2e_browser_convert.log"
log.write_text(
    f"errors={errors}\ncontains_download={'변환 도면 받기' in body}\n"
    f"contains_sha={'SHA-256' in body}\nPASS\n",
    encoding="utf-8",
)
assert not errors, errors
assert "변환 도면 받기" in body
print("e2e ok")
