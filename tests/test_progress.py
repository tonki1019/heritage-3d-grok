"""Convert reports real staged progress; status file reaches 100 without mutating 원본."""
from __future__ import annotations

from pathlib import Path

from heritage_convert.convert import convert_drawing
from heritage_convert.ingest import sha256_file
from heritage_convert.jobs import execute_convert_job, read_status
from tests.conftest import write_cube_stl


def test_convert_progress_callback_reaches_100(cube_stl: Path, tmp_path: Path) -> None:
    events: list[tuple[int, str]] = []

    def progress(percent: int, message: str, stage: str) -> None:
        events.append((int(percent), str(stage)))

    before = sha256_file(cube_stl)
    convert_drawing(cube_stl, tmp_path / "job", with_grok=False, progress=progress)
    assert sha256_file(cube_stl) == before
    assert events
    percents = [p for p, _ in events]
    assert percents[-1] == 100
    assert percents == sorted(percents)
    stages = {s for _, s in events}
    assert "inspect" in stages
    assert "stand" in stages


def test_execute_convert_job_writes_status(cube_stl: Path, tmp_path: Path) -> None:
    job = tmp_path / "job"
    execute_convert_job(cube_stl, job, with_grok=False, job_id="testjob")
    status = read_status(job)
    assert status["done"] is True
    assert status["percent"] == 100
    assert status.get("error") in (None, "")
    assert status.get("result", {}).get("original_sha256") == sha256_file(cube_stl)
    assert Path(job / "converted" / "practical_tool.3mf").is_file()


def test_convert_start_and_status_json(tmp_path, monkeypatch) -> None:
    from heritage_convert.jobs import write_status
    from app import create_app

    def fake_execute(source, job_dir, with_grok=True, job_id=""):
        write_status(
            job_dir,
            percent=100,
            message="변환이 끝났습니다",
            stage="done",
            done=True,
            result={
                "job_id": job_id,
                "analysis_text": "휴대폰 거치대",
                "grok_status": "ok",
                "history": [],
                "converted_download": f"/jobs/{job_id}/converted",
                "original_download": f"/jobs/{job_id}/original",
                "original_sha256": "abc",
                "inspection": {},
            },
            job_id=job_id,
        )

    monkeypatch.setattr("app.execute_convert_job", fake_execute)
    client = create_app(tmp_path / "jobs").test_client()
    cube = write_cube_stl(tmp_path / "x.stl")
    started = client.post("/api/convert/start", data={"file": (cube.open("rb"), "x.stl")})
    assert started.status_code == 200
    assert "json" in (started.content_type or "")
    job_id = started.get_json()["job_id"]
    import time

    status = None
    for _ in range(50):
        status = client.get(f"/api/jobs/{job_id}/status").get_json()
        if status and status.get("done"):
            break
        time.sleep(0.05)
    assert status["done"] is True
    assert status["percent"] == 100
    assert status["result"]["analysis_text"]
