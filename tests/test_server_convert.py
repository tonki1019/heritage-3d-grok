"""Gating: real web entry point, upload + 변환, original hash unchanged. Two launches."""
from __future__ import annotations

import hashlib
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests

from tests.conftest import ROOT, SCRATCH, sha256_file, write_cube_stl


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_alive(base: str, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            resp = requests.get(base + "/", timeout=1.5)
            if resp.status_code == 200:
                return
            last = resp.status_code
        except Exception as exc:  # noqa: BLE001
            last = exc
        time.sleep(0.2)
    raise AssertionError(f"server did not start: {last}")


def _run_one_launch(log_path: Path, fixture: Path) -> None:
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "app.py"), "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    lines: list[str] = []
    try:
        _wait_alive(base)
        before = sha256_file(fixture)
        with fixture.open("rb") as handle:
            resp = requests.post(
                base + "/api/convert",
                files={"file": (fixture.name, handle, "application/octet-stream")},
                timeout=120,
            )
        body = resp.text
        lines.append(f"status={resp.status_code}")
        lines.append(body[:4000])
        assert resp.status_code == 200, body
        payload = resp.json()
        assert payload.get("converted_download"), payload
        after = sha256_file(fixture)
        assert after == before
        lines.append(f"original_sha256={before}")
        lines.append(f"reported_sha256={payload.get('original_sha256')}")
        assert payload.get("original_sha256") == before

        analysis = payload.get("analysis_text") or ""
        grok_status = payload.get("grok_status") or ""
        if grok_status == "ok":
            assert analysis.strip(), payload
        else:
            lines.append(f"grok_status={grok_status}")

        dl = requests.get(base + payload["converted_download"], timeout=60)
        assert dl.status_code == 200
        assert len(dl.content) > 80
        orig_dl = requests.get(base + payload["original_download"], timeout=60)
        assert orig_dl.status_code == 200
        assert hashlib.sha256(orig_dl.content).hexdigest() == before
        lines.append("PASS")
    finally:
        proc.terminate()
        try:
            out, _ = proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, _ = proc.communicate(timeout=5)
        log_path.write_text("\n".join(lines) + "\n--- server ---\n" + (out or ""), encoding="utf-8")


def test_live_server_convert_twice(tmp_path: Path) -> None:
    fixture = write_cube_stl(tmp_path / "fixture.stl")
    _run_one_launch(SCRATCH / "server_convert_1.log", fixture)
    _run_one_launch(SCRATCH / "server_convert_2.log", fixture)


def test_index_has_convert_control() -> None:
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    assert "변환" in html
    assert 'type="file"' in html or "file" in html
    assert 'id="dl-converted"' in html
    assert 'href="/jobs/' not in html
    assert "<button" in html and 'id="dl-converted"' in html
    assert 'id="chat-input"' in html
    assert "수정 요청" in html
    assert 'id="progress"' in html
    assert "MakerWorld" in html
    assert 'id="mw-upload"' in html
    assert 'id="mw-photos"' in html
