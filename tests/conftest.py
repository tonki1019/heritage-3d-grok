from __future__ import annotations

import hashlib
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import pytest
import trimesh

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SCRATCH = Path(os.environ.get("HERITAGE_TEST_SCRATCH") or (Path(tempfile.gettempdir()) / "heritage-3d-grok-tests"))
SCRATCH.mkdir(parents=True, exist_ok=True)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_cube_stl(path: Path, size: float = 10.0) -> Path:
    mesh = trimesh.creation.box(extents=[size, size, size])
    mesh.apply_translation([size / 2.0, size / 2.0, size / 2.0])
    path.parent.mkdir(parents=True, exist_ok=True)
    mesh.export(path)
    return path


@pytest.fixture
def cube_stl(tmp_path: Path) -> Path:
    return write_cube_stl(tmp_path / "artifact.stl", size=10.0)
