from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

ProgressFn = Optional[Callable[[int, str, str], None]]

from heritage_convert.grok_analysis import GrokUnavailable, analyze_drawing
from heritage_convert.ingest import freeze_original, sha256_file
from heritage_convert.inspect_mesh import inspect_source, load_mesh
from heritage_convert.revise import save_job_state
from heritage_convert.toolgen import build_practical_tool, defaults_for_mesh


@dataclass
class ConvertResult:
    original_sha256: str
    original_path: str
    converted_path: str
    analysis_text: str
    grok_status: str
    inspection: dict = field(default_factory=dict)


def _emit(progress: ProgressFn, percent: int, message: str, stage: str) -> None:
    if progress:
        progress(int(percent), message, stage)


def convert_drawing(
    source: Path,
    dest_dir: Path,
    with_grok: bool = True,
    progress: ProgressFn = None,
) -> ConvertResult:
    source = Path(source)
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    size_mb = source.stat().st_size / (1024 * 1024)
    _emit(progress, 8, f"원본 복사·해시 중 ({size_mb:.1f} MB)", "copy")
    frozen = freeze_original(source, dest_dir / "original")
    if sha256_file(source) != frozen.sha256:
        raise RuntimeError("source drawing was mutated during ingest")
    _emit(progress, 28, "도면 크기와 형태를 측정하는 중", "inspect")
    inspection = inspect_source(frozen.path)
    faces = inspection.get("faces") or 0
    _emit(progress, 42, f"면 {faces}개를 읽었습니다. 스탠드 치수를 잡는 중", "measure")
    params = defaults_for_mesh(load_mesh(frozen.path))
    _emit(
        progress,
        58,
        "소켓 스탠드를 만들고 원본 메시를 그대로 담는 중 (큰 파일은 여기서 더 걸립니다)",
        "stand",
    )
    converted = build_practical_tool(
        frozen.path, dest_dir / "converted" / "practical_tool.3mf", params=params
    )
    if sha256_file(source) != frozen.sha256:
        raise RuntimeError("source drawing was mutated during tool generation")
    if sha256_file(frozen.path) != frozen.sha256:
        raise RuntimeError("frozen original was mutated")

    analysis_text = ""
    grok_status = "unavailable"
    if with_grok:
        _emit(progress, 78, "Grok이 도면을 판독하는 중 (파일 크기와 거의 무관, 20~40초)", "grok")
        try:
            analysis = analyze_drawing(inspection)
            analysis_text = analysis.text
            grok_status = "ok"
        except GrokUnavailable:
            grok_status = "unavailable"
            analysis_text = ""
        except Exception:
            grok_status = "error"
            analysis_text = ""

    history = []
    if analysis_text:
        history.append({"role": "assistant", "text": analysis_text, "refused": False})
    else:
        history.append(
            {
                "role": "assistant",
                "text": "원본은 보존했고 소켓 스탠드를 만들었습니다. 높이, 펜꽂이, 휴대폰 거치 여부를 이 대화에서 바꿔 주세요.",
                "refused": False,
            }
        )
    save_job_state(dest_dir, params, history)
    _emit(progress, 100, "변환이 끝났습니다", "done")

    return ConvertResult(
        original_sha256=frozen.sha256,
        original_path=str(frozen.path),
        converted_path=str(converted),
        analysis_text=analysis_text,
        grok_status=grok_status,
        inspection=inspection,
    )
