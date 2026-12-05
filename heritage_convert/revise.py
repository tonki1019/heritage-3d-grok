from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from heritage_convert.grok_analysis import GrokUnavailable, resolve_api_key
from heritage_convert.ingest import sha256_file
from heritage_convert.stand_params import StandParams
from heritage_convert.toolgen import build_practical_tool


@dataclass
class ReviseResult:
    reply: str
    refused: bool
    params: dict
    history: list
    original_sha256: str
    converted_path: str


def load_params(job_dir: Path) -> StandParams:
    path = Path(job_dir) / "params.json"
    if not path.is_file():
        return StandParams()
    return StandParams.from_dict(json.loads(path.read_text(encoding="utf-8")))


def load_chat(job_dir: Path) -> list:
    path = Path(job_dir) / "chat.json"
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []


def save_job_state(job_dir: Path, params: StandParams, history: list) -> None:
    job_dir = Path(job_dir)
    (job_dir / "params.json").write_text(
        json.dumps(params.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (job_dir / "chat.json").write_text(
        json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _frozen_original(job_dir: Path) -> Path:
    orig = Path(job_dir) / "original"
    files = [p for p in orig.iterdir() if p.is_file()] if orig.is_dir() else []
    if not files:
        raise FileNotFoundError("frozen original missing")
    return files[0]


def apply_revision_rules(message: str, params: StandParams) -> tuple[StandParams, str, bool]:
    text = message.strip()
    lowered = text.lower()
    if any(k in text for k in ("깎", "잘라", "리메시", "스케일", "얼굴", "불상 본체", "원본을 깎")) or (
        "원본" in text and any(k in text for k in ("수정", "변형", "축소", "확대"))
    ):
        return (
            params,
            "원본 유물 메시는 깎거나 스케일하거나 자를 수 없습니다. 스탠드·소켓·거치 부분만 말해 주세요.",
            True,
        )

    changed: list[str] = []
    next_params = StandParams.from_dict(params.to_dict())
    if any(k in text for k in ("높", "키우", "두껍")) or "taller" in lowered:
        next_params.socket_h = min(40.0, next_params.socket_h * 1.8)
        next_params.floor_t = min(20.0, next_params.floor_t + 2.0)
        next_params.phone_h = min(30.0, next_params.phone_h + 4.0)
        next_params.lip_h = min(20.0, next_params.lip_h + 2.0)
        changed.append("스탠드 높이와 바닥 두께를 키웠습니다")
    if any(k in text for k in ("낮", "얇")) or "shorter" in lowered:
        next_params.socket_h = max(3.0, next_params.socket_h * 0.7)
        next_params.floor_t = max(1.5, next_params.floor_t - 1.0)
        changed.append("스탠드를 낮고 얇게 맞췄습니다")
    if any(k in text for k in ("펜", "연필", "필통", "필기구")):
        next_params.include_pen_tray = True
        changed.append("펜꽂이 트레이를 추가했습니다")
    if any(k in text for k in ("휴대폰", "핸드폰", "폰 거치", "폰거치")) and any(
        k in text for k in ("빼", "없", "삭제", "제거")
    ):
        next_params.include_phone = False
        changed.append("휴대폰 거치 부분을 빼었습니다")
    if "휴대폰" in text and "추가" in text:
        next_params.include_phone = True
        changed.append("휴대폰 거치를 넣었습니다")
    if any(k in text for k in ("여유", "헐겁", "느슨")):
        next_params.clear = min(12.0, next_params.clear + 1.4)
        changed.append("소켓 여유를 늘렸습니다")
    if any(k in text for k in ("꽉", "타이트", "딱 맞게")):
        next_params.clear = max(0.4, next_params.clear - 0.8)
        changed.append("소켓을 더 타이트하게 맞췄습니다")
    if any(k in text for k in ("넓", "크게")) and "높" not in text:
        next_params.extra_margin = min(30.0, next_params.extra_margin + 6.0)
        changed.append("스탠드 바닥을 넓혔습니다")

    next_params.clamp()
    if not changed:
        return (
            params,
            "원본은 그대로 두고 스탠드만 고칩니다. 예: 더 높게, 펜꽂이 추가, 휴대폰 거치 빼기, 소켓 여유 늘리기.",
            False,
        )
    return next_params, "원본은 그대로 두었습니다. " + ", ".join(changed) + ".", False


def _grok_revise(message: str, params: StandParams, history: list) -> tuple[StandParams, str, bool] | None:
    key = resolve_api_key()
    if not key:
        return None
    try:
        from openai import OpenAI
        from heritage_convert.grok_analysis import GROK_MODEL, XAI_BASE_URL
    except Exception:
        return None
    prompt = (
        "한국 문화유산 3D 도면의 실용 스탠드만 수정합니다. 원본 유물 메시는 절대 깎거나 "
        "스케일하거나 불리언 절단하지 않습니다.\n"
        f"현재 스탠드 파라미터:\n{json.dumps(params.to_dict(), ensure_ascii=False)}\n"
        f"최근 대화:\n{json.dumps(history[-6:], ensure_ascii=False)}\n"
        f"사용자 요청: {message}\n\n"
        "JSON만 출력하세요. 키: reply(한국어), refused(bool), params(객체, 현재 파라미터를 수정한 전체).\n"
        "원본 유물을 깎/자르/스케일 요청이면 refused=true 및 params 유지."
    )
    try:
        client = OpenAI(api_key=key, base_url=XAI_BASE_URL)
        response = client.responses.create(model=GROK_MODEL, input=prompt)
        raw = (getattr(response, "output_text", None) or "").strip()
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end <= start:
            return None
        data = json.loads(raw[start : end + 1])
        refused = bool(data.get("refused"))
        reply = str(data.get("reply") or "").strip()
        merged = params.to_dict()
        if isinstance(data.get("params"), dict) and not refused:
            merged.update(data["params"])
        return StandParams.from_dict(merged).clamp(), reply or "반영했습니다.", refused
    except (GrokUnavailable, Exception):
        return None


def revise_job(
    job_dir: Path,
    message: str,
    with_grok: bool = True,
    progress: Optional[Callable[[int, str, str], None]] = None,
) -> ReviseResult:
    job_dir = Path(job_dir)
    frozen = _frozen_original(job_dir)
    digest = sha256_file(frozen)
    params = load_params(job_dir)
    history = load_chat(job_dir)
    history.append({"role": "user", "text": message.strip()})

    def emit(percent: int, text: str, stage: str) -> None:
        if progress:
            progress(percent, text, stage)

    emit(18, "요청을 해석하는 중", "parse")
    grok_out = None
    if with_grok:
        emit(40, "Grok이 수정안을 검토하는 중", "grok")
        grok_out = _grok_revise(message, params, history)
    if grok_out is None:
        next_params, reply, refused = apply_revision_rules(message, params)
    else:
        next_params, reply, refused = grok_out

    if not refused:
        emit(72, "스탠드만 다시 그리는 중 (원본 메시는 그대로)", "stand")
        dest = job_dir / "converted" / "practical_tool.3mf"
        build_practical_tool(frozen, dest, params=next_params)
        if sha256_file(frozen) != digest:
            raise RuntimeError("frozen original was mutated during revision")
        params = next_params

    history.append({"role": "assistant", "text": reply, "refused": refused})
    save_job_state(job_dir, params, history)
    emit(100, "수정을 반영했습니다", "done")
    return ReviseResult(
        reply=reply,
        refused=refused,
        params=params.to_dict(),
        history=history,
        original_sha256=digest,
        converted_path=str(job_dir / "converted" / "practical_tool.3mf"),
    )
