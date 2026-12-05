"""API must never return HTML to 변환; errors are JSON."""
from __future__ import annotations

from pathlib import Path

from heritage_convert.convert import ConvertResult
from tests.conftest import sha256_file, write_cube_stl


def test_convert_exception_returns_json(tmp_path, monkeypatch) -> None:
    from app import create_app

    def boom(*_args, **_kwargs):
        raise RuntimeError("simulated convert crash")

    monkeypatch.setattr("app.convert_drawing", boom)
    client = create_app(tmp_path / "jobs").test_client()
    cube = write_cube_stl(tmp_path / "x.stl")
    resp = client.post("/api/convert", data={"file": (cube.open("rb"), "x.stl")})
    assert resp.status_code == 500
    assert "json" in (resp.content_type or "")
    payload = resp.get_json()
    assert payload is not None
    assert "error" in payload
    assert "simulated convert crash" in payload["error"]
    assert not (resp.get_data(as_text=True).lstrip().lower().startswith("<!doctype"))


def test_convert_json_does_not_force_a_file_download(tmp_path, monkeypatch) -> None:
    from app import create_app

    def fake_convert(source, dest_dir):
        dest_dir = Path(dest_dir)
        converted = dest_dir / "converted"
        converted.mkdir(parents=True, exist_ok=True)
        tool = converted / "practical_tool.3mf"
        tool.write_bytes(b"PK\x03\x04" + b"0" * 120)
        original_dir = dest_dir / "original"
        original_dir.mkdir(parents=True, exist_ok=True)
        frozen = original_dir / Path(source).name
        frozen.write_bytes(Path(source).read_bytes())
        return ConvertResult(
            original_sha256=sha256_file(frozen),
            original_path=str(frozen),
            converted_path=str(tool),
            analysis_text="휴대폰 거치대",
            grok_status="ok",
            inspection={"faces": 12, "verts": 8, "kind_guess": "heritage_artifact", "extents_mm": [10, 10, 10]},
        )

    monkeypatch.setattr("app.convert_drawing", fake_convert)
    client = create_app(tmp_path / "jobs").test_client()
    cube = write_cube_stl(tmp_path / "x.stl")
    resp = client.post("/api/convert", data={"file": (cube.open("rb"), "x.stl")})
    assert resp.status_code == 200
    assert "json" in (resp.content_type or "")
    assert "attachment" not in (resp.headers.get("Content-Disposition") or "").lower()
    payload = resp.get_json()
    job = payload["job_id"]
    inline = client.get(f"/jobs/{job}/converted")
    assert inline.status_code == 200
    assert "attachment" not in (inline.headers.get("Content-Disposition") or "").lower()
    saved = client.get(f"/jobs/{job}/converted?save=1")
    assert saved.status_code == 200
    assert "attachment" in (saved.headers.get("Content-Disposition") or "").lower()
