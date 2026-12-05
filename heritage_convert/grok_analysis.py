from __future__ import annotations

import json
import os
from dataclasses import dataclass

XAI_BASE_URL = os.environ.get("XAI_BASE_URL", "https://api.x.ai/v1")
GROK_MODEL = os.environ.get("XAI_MODEL", "grok-4.6")


class GrokUnavailable(RuntimeError):
    """Raised when XAI_API_KEY is not configured."""


class GrokAnalysisError(RuntimeError):
    """Raised when the xAI API returns an empty or invalid analysis."""


@dataclass(frozen=True)
class AnalysisResult:
    text: str
    model: str


def _prompt(inspection: dict) -> str:
    return (
        "당신은 한국 문화유산 3D 도면을 읽고, 원본 메시를 리메시·불리언 절단·스케일 변경 "
        "없이 보존한 채 실용 도구로 쓰는 방법을 연구하는 전문가입니다.\n"
        "아래는 업로드된 도면의 측정값입니다.\n"
        f"{json.dumps(inspection, ensure_ascii=False, indent=2)}\n\n"
        "다음을 한국어로 답하세요.\n"
        "1) 이 도면이 무엇인지 판독하세요 (불상, 어좌, 판불, 기타 유물 등).\n"
        "2) 원본을 소켓/크래들에 올려 쓰는 방식으로, 원본을 해치지 않는 실용 도구를 하나 제안하세요.\n"
        "3) 반드시 구체적인 사용 용도 이름을 밝히세요. 예: 휴대폰 거치대, 독서 스탠드, 필기구 트레이.\n"
        "추측이면 추측이라고 적되, 빈 답은 금지입니다."
    )


def resolve_api_key(explicit: str | None = None) -> str | None:
    """Resolve xAI API key from an explicit argument or the standard XAI_API_KEY env var."""
    if explicit and explicit.strip():
        return explicit.strip()
    env_key = os.environ.get("XAI_API_KEY", "").strip()
    return env_key or None


def analyze_drawing(
    inspection: dict,
    api_key: str | None = None,
    *,
    model: str | None = None,
    base_url: str | None = None,
) -> AnalysisResult:
    key = resolve_api_key(api_key)
    if not key:
        raise GrokUnavailable("XAI_API_KEY is not set")
    from openai import OpenAI

    target_model = (model or os.environ.get("XAI_MODEL") or GROK_MODEL).strip()
    target_base = (base_url or os.environ.get("XAI_BASE_URL") or XAI_BASE_URL).strip()
    client = OpenAI(api_key=key, base_url=target_base)
    response = client.responses.create(model=target_model, input=_prompt(inspection))
    text = (getattr(response, "output_text", None) or "").strip()
    if not text:
        raise GrokAnalysisError("Grok returned empty analysis")
    return AnalysisResult(text=text, model=target_model)
