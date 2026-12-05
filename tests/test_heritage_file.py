"""Evidence: convert a real folder drawing without mutating it."""
from __future__ import annotations

from pathlib import Path

import pytest
import trimesh

from heritage_convert.convert import convert_drawing
from heritage_convert.ingest import sha256_file
from tests.conftest import SCRATCH

WORKSPACE = Path(__file__).resolve().parents[2]
THRONE = WORKSPACE / "throne_official_original_geometry_bambu_project.3mf"
STATUE = WORKSPACE / "석가모니.3mf"


@pytest.mark.parametrize("source", [THRONE, STATUE], ids=["throne", "statue"])
def test_real_heritage_file_is_not_mutated(source: Path, tmp_path: Path) -> None:
    if not source.is_file():
        pytest.skip(f"missing {source.name}")
    if source.stat().st_size > 80 * 1024 * 1024:
        pytest.skip("oversized mesh excluded")
    before = sha256_file(source)
    result = convert_drawing(source, tmp_path / "job")
    after = sha256_file(source)
    assert after == before == result.original_sha256
    loaded = trimesh.load(result.converted_path, force=None, process=False)
    if isinstance(loaded, trimesh.Scene):
        faces = sum(len(g.faces) for g in loaded.geometry.values())
    else:
        faces = len(loaded.faces)
    assert faces > 0
    log = SCRATCH / f"heritage_{source.stem}.log"
    log.write_text(
        "\n".join(
            [
                f"source={source}",
                f"sha256={before}",
                f"converted={result.converted_path}",
                f"faces={faces}",
                f"kind={result.inspection.get('kind_guess')}",
                "PASS",
            ]
        ),
        encoding="utf-8",
    )
