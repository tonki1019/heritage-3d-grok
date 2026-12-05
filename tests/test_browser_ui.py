"""Headless browser check of the real site: 변환 control, upload, filled page."""
from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests

from tests.conftest import ROOT, SCRATCH


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_browser_shows_convert_and_upload_controls() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # noqa: BLE001
        (SCRATCH / "browser_unavailable.log").write_text(str(exc), encoding="utf-8")
        pytest.skip(f"playwright import failed: {exc}")

    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "app.py"), "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    errors: list[str] = []
    try:
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                if requests.get(base + "/", timeout=1).status_code == 200:
                    break
            except Exception:
                time.sleep(0.2)
        else:
            raise AssertionError("server did not start")

        with sync_playwright() as pw:
            browser = None
            launch_errors = []
            for kwargs in ({"headless": True, "channel": "chrome"}, {"headless": True}):
                try:
                    browser = pw.chromium.launch(**kwargs)
                    break
                except Exception as exc:  # noqa: BLE001
                    launch_errors.append(str(exc))
            if browser is None:
                (SCRATCH / "browser_unavailable.log").write_text("\n".join(launch_errors), encoding="utf-8")
                pytest.skip("chromium launch failed: " + launch_errors[-1])
            page = browser.new_page()
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.goto(base + "/", wait_until="domcontentloaded")
            body = page.inner_text("body")
            assert "변환" in body
            assert page.locator("#convert").count() == 1
            assert page.locator("input[type=file]").count() == 1
            box = page.locator("body").bounding_box()
            assert box and box["width"] > 200 and box["height"] > 200
            shot = SCRATCH / "site.png"
            page.screenshot(path=str(shot), full_page=True)
            browser.close()
        assert not errors, errors
        assert shot.is_file() and shot.stat().st_size > 1000
    finally:
        proc.terminate()
        try:
            proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate(timeout=5)
