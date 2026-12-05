"""Gating tests: convert path must freeze 원본 bytes and emit a new loadable drawing."""
from __future__ import annotations

from pathlib import Path

import trimesh

from heritage_convert.convert import convert_drawing
from tests.conftest import SCRATCH, sha256_file


def _face_count(loaded) -> int:
    if isinstance(loaded, trimesh.Scene):
        return int(sum(len(g.faces) for g in loaded.geometry.values()))
    return int(len(loaded.faces))


def test_convert_preserves_original_bytes_and_emits_new_drawing(cube_stl: Path, tmp_path: Path) -> None:
    before = sha256_file(cube_stl)
    before_bytes = cube_stl.read_bytes()
    job = tmp_path / "job"
    result = convert_drawing(cube_stl, job)

    after = sha256_file(cube_stl)
    assert after == before
    assert cube_stl.read_bytes() == before_bytes
    assert result.original_sha256 == before

    frozen = Path(result.original_path)
    assert frozen.is_file()
    assert frozen.resolve() != cube_stl.resolve()
    assert sha256_file(frozen) == before

    converted = Path(result.converted_path)
    assert converted.is_file()
    assert converted.resolve() != cube_stl.resolve()
    assert converted.resolve() != frozen.resolve()
    assert converted.suffix.lower() in {".3mf", ".stl"}

    loaded = trimesh.load(converted, force=None, process=False)
    faces = _face_count(loaded)
    assert faces > 0

    # Original mesh in the result is not scaled: extents of the preserved object match source.
    source_mesh = trimesh.load(cube_stl, force="mesh", process=False)
    geoms = loaded.geometry if isinstance(loaded, trimesh.Scene) else {"mesh": loaded}
    original_parts = [g for name, g in geoms.items() if "original" in name.lower()]
    assert original_parts, "converted drawing must contain an unmodified original part"
    orig_part = original_parts[0]
    assert orig_part.faces.shape[0] == source_mesh.faces.shape[0]
    assert abs(float(orig_part.extents.max() - source_mesh.extents.max())) < 1e-3

    log = SCRATCH / "convert_preserve.log"
    log.write_text(
        "\n".join(
            [
                f"source={cube_stl}",
                f"sha256_before={before}",
                f"sha256_after={after}",
                f"frozen={frozen}",
                f"converted={converted}",
                f"converted_faces={faces}",
                f"original_part_faces={int(orig_part.faces.shape[0])}",
                "PASS",
            ]
        ),
        encoding="utf-8",
    )
