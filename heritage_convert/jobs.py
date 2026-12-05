from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from heritage_convert.convert import ConvertResult, convert_drawing
from heritage_convert.revise import load_chat, revise_job

ProgressFn = Callable[[int, str, str], None]


def status_path(job_dir: Path) -> Path:
    return Path(job_dir) / "status.json"


def write_status(
    job_dir: Path,
    *,
    percent: int,
    message: str,
    stage: str,
    done: bool = False,
    error: str | None = None,
    result: dict | None = None,
    job_id: str = "",
) -> None:
    job_dir = Path(job_dir)
    job_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "percent": int(max(0, min(100, percent))),
        "message": message,
        "stage": stage,
        "done": bool(done),
        "error": error,
        "result": result,
        "job_id": job_id,
    }
    tmp = job_dir / "status.json.tmp"
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp.replace(status_path(job_dir))


def _empty_status() -> dict:
    return {
        "percent": 0,
        "message": "대기 중",
        "stage": "queued",
        "done": False,
        "error": None,
        "result": None,
        "job_id": "",
    }


def read_status(job_dir: Path) -> dict:
    path = status_path(job_dir)
    if not path.is_file():
        return _empty_status()
    try:
        raw = path.read_text(encoding="utf-8").strip()
        if not raw:
            return _empty_status()
        data = json.loads(raw)
        if not isinstance(data, dict):
            return _empty_status()
        return data
    except (OSError, json.JSONDecodeError):
        return _empty_status()


def result_payload(job_id: str, result: ConvertResult, job_dir: Path) -> dict:
    return {
        "job_id": job_id,
        "original_sha256": result.original_sha256,
        "analysis_text": result.analysis_text,
        "grok_status": result.grok_status,
        "inspection": result.inspection,
        "history": load_chat(job_dir),
        "converted_download": f"/jobs/{job_id}/converted",
        "original_download": f"/jobs/{job_id}/original",
    }


def execute_convert_job(
    source: Path,
    job_dir: Path,
    *,
    with_grok: bool = True,
    job_id: str = "",
) -> ConvertResult:
    job_dir = Path(job_dir)

    def progress(percent: int, message: str, stage: str) -> None:
        write_status(
            job_dir,
            percent=percent,
            message=message,
            stage=stage,
            done=False,
            job_id=job_id,
        )

    write_status(job_dir, percent=2, message="작업을 시작합니다", stage="start", job_id=job_id)
    try:
        result = convert_drawing(source, job_dir, with_grok=with_grok, progress=progress)
        write_status(
            job_dir,
            percent=100,
            message="변환이 끝났습니다",
            stage="done",
            done=True,
            result=result_payload(job_id, result, job_dir),
            job_id=job_id,
        )
        return result
    except Exception as exc:
        write_status(
            job_dir,
            percent=100,
            message=str(exc),
            stage="error",
            done=True,
            error=str(exc),
            job_id=job_id,
        )
        raise


def execute_revise_job(job_dir: Path, message: str, *, job_id: str = "", with_grok: bool = True):
    job_dir = Path(job_dir)

    def progress(percent: int, text: str, stage: str) -> None:
        write_status(
            job_dir,
            percent=percent,
            message=text,
            stage=stage,
            done=False,
            job_id=job_id,
        )

    write_status(job_dir, percent=5, message="수정 요청을 읽는 중", stage="revise", job_id=job_id)
    try:
        revised = revise_job(job_dir, message, with_grok=with_grok, progress=progress)
        payload = {
            "reply": revised.reply,
            "refused": revised.refused,
            "params": revised.params,
            "history": revised.history,
            "original_sha256": revised.original_sha256,
            "converted_download": f"/jobs/{job_id}/converted",
            "original_download": f"/jobs/{job_id}/original",
        }
        write_status(
            job_dir,
            percent=100,
            message="수정을 반영했습니다",
            stage="done",
            done=True,
            result=payload,
            job_id=job_id,
        )
        return revised
    except Exception as exc:
        write_status(
            job_dir,
            percent=100,
            message=str(exc),
            stage="error",
            done=True,
            error=str(exc),
            job_id=job_id,
        )
        raise
