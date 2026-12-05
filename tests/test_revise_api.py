"""HTTP chat revision uses JSON and does not mutate the uploaded file."""
from __future__ import annotations

from heritage_convert.convert import ConvertResult, convert_drawing
from tests.conftest import write_cube_stl


def test_api_revise_chat_roundtrip(tmp_path, monkeypatch) -> None:
    from app import create_app

    monkeypatch.setattr(
        "heritage_convert.convert.analyze_drawing",
        lambda *_a, **_k: type("A", (), {"text": "휴대폰 거치대"})(),
    )
    # Keep convert real (mesh) but skip live Grok on first convert.
    def convert_no_grok(source, dest_dir):
        return convert_drawing(source, dest_dir, with_grok=False)

    monkeypatch.setattr("app.convert_drawing", convert_no_grok)
    monkeypatch.setattr("heritage_convert.revise._grok_revise", lambda *_a, **_k: None)
    data = tmp_path / "jobs"
    client = create_app(data).test_client()
    cube = write_cube_stl(tmp_path / "x.stl")
    raw = cube.read_bytes()
    posted = client.post("/api/convert", data={"file": (cube.open("rb"), "x.stl")})
    assert posted.status_code == 200, posted.get_data(as_text=True)
    job_id = posted.get_json()["job_id"]
    html = client.get("/").get_data(as_text=True)
    assert "chat-input" in html
    assert "수정 요청" in html
    resp = client.post(f"/api/jobs/{job_id}/revise", json={"message": "펜꽂이를 추가해 주세요"})
    assert resp.status_code == 200
    assert "json" in (resp.content_type or "")
    payload = resp.get_json()
    assert payload["reply"]
    assert payload.get("refused") is False
    assert payload["params"].get("include_pen_tray") is True or ("펜" in payload["reply"] or "필" in payload["reply"])
    assert cube.read_bytes() == raw
    assert client.get(f"/jobs/{job_id}/converted").status_code == 200
