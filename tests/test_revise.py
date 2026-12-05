"""Revision chat must change the stand, never the frozen original bytes."""
from __future__ import annotations

from pathlib import Path

import trimesh

from heritage_convert.convert import convert_drawing
from heritage_convert.ingest import sha256_file
from heritage_convert.revise import revise_job
from tests.conftest import SCRATCH


def _stand_extents(path: Path):
    loaded = trimesh.load(path, force=None, process=False)
    geoms = loaded.geometry if isinstance(loaded, trimesh.Scene) else {"mesh": loaded}
    stands = [g for name, g in geoms.items() if "stand" in str(name).lower()]
    assert stands, list(geoms)
    return stands[0].extents


def test_taller_request_grows_stand_and_keeps_original(cube_stl: Path, tmp_path: Path) -> None:
    job = tmp_path / "job"
    result = convert_drawing(cube_stl, job, with_grok=False)
    before = sha256_file(cube_stl)
    frozen_before = sha256_file(Path(result.original_path))
    z_before = float(_stand_extents(Path(result.converted_path))[2])

    revised = revise_job(job, "스탠드를 더 높게 만들어 주세요", with_grok=False)

    assert sha256_file(cube_stl) == before
    assert sha256_file(Path(result.original_path)) == frozen_before == before
    assert revised.refused is False
    assert revised.reply.strip()
    z_after = float(_stand_extents(Path(result.converted_path))[2])
    assert z_after > z_before + 0.5
    assert any(m["role"] == "user" for m in revised.history)
    (SCRATCH / "revise_taller.log").write_text(
        f"z_before={z_before}\nz_after={z_after}\nreply={revised.reply}\nPASS\n",
        encoding="utf-8",
    )


def test_refuse_to_cut_original_statue(cube_stl: Path, tmp_path: Path) -> None:
    job = tmp_path / "job"
    result = convert_drawing(cube_stl, job, with_grok=False)
    before = sha256_file(Path(result.original_path))
    revised = revise_job(job, "불상 얼굴을 깎아서 납작하게 해 주세요", with_grok=False)
    assert revised.refused is True
    assert sha256_file(Path(result.original_path)) == before
    assert "원본" in revised.reply or "보존" in revised.reply
