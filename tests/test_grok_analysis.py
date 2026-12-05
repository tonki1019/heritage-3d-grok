"""Tests for xAI Grok Responses API analysis integration."""
from __future__ import annotations

import pytest

from heritage_convert.grok_analysis import GrokUnavailable, analyze_drawing, resolve_api_key
from tests.conftest import SCRATCH

SAMPLE_INSPECTION = {
    "filename": "artifact.stl",
    "kind_guess": "seated_statue",
    "faces": 12,
    "verts": 8,
    "extents_mm": [10.0, 10.0, 10.0],
    "watertight": True,
}


def _mentions_practical_use(text: str) -> bool:
    lowered = text.lower()
    needles = [
        "stand",
        "holder",
        "tray",
        "organizer",
        "book",
        "phone",
        "pen",
        "desk",
        "cradle",
        "socket",
        "스탠드",
        "거치",
        "받침대",
        "필통",
        "트레이",
        "독서",
        "문구",
        "정리",
        "소켓",
        "거치대",
    ]
    return any(n.lower() in lowered if n.isascii() else n in text for n in needles)


def test_resolve_api_key_reads_standard_env_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    assert resolve_api_key() is None
    assert resolve_api_key("  xai-explicit-key  ") == "xai-explicit-key"
    monkeypatch.setenv("XAI_API_KEY", "xai-env-key")
    assert resolve_api_key() == "xai-env-key"


def test_analyze_drawing_raises_when_key_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    with pytest.raises(GrokUnavailable):
        analyze_drawing(SAMPLE_INSPECTION)


def test_grok_analysis_returns_nonempty_practical_use() -> None:
    log_missing = SCRATCH / "grok_unavailable.log"
    if not resolve_api_key():
        log_missing.write_text(
            "XAI_API_KEY is unset; live Grok analysis cannot be verified in this environment.\n",
            encoding="utf-8",
        )
        pytest.skip("XAI_API_KEY unset — skipping live xAI API check")

    result = analyze_drawing(SAMPLE_INSPECTION)
    assert result.text.strip(), "Grok analysis text must be non-empty"
    assert _mentions_practical_use(result.text), result.text[:500]
    (SCRATCH / "grok_analysis.log").write_text(result.text, encoding="utf-8")
