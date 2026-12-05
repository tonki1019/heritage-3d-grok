from __future__ import annotations

from pathlib import Path

import numpy as np
import trimesh


def load_mesh(path: Path) -> trimesh.Trimesh:
    loaded = trimesh.load(Path(path), force="mesh", process=False)
    if isinstance(loaded, trimesh.Scene):
        loaded = trimesh.util.concatenate(tuple(loaded.geometry.values()))
    if not isinstance(loaded, trimesh.Trimesh):
        raise ValueError(f"unsupported mesh in {path}")
    return loaded


def classify_kind(extents: np.ndarray) -> str:
    x, y, z = (float(v) for v in extents)
    shortest, longest = min(x, y, z), max(x, y, z)
    if z >= 1.35 * max(x, y) and z >= 25.0:
        return "seated_or_standing_statue"
    if shortest < 8.0 and longest >= 20.0:
        return "plaque_or_relief"
    if max(x, y) >= 1.4 * z and max(x, y) >= 20.0:
        return "throne_or_furniture"
    return "heritage_artifact"


def inspect_source(path: Path) -> dict:
    mesh = load_mesh(path)
    extents = np.asarray(mesh.extents, dtype=float)
    bounds = np.asarray(mesh.bounds, dtype=float)
    bottom = mesh.vertices[mesh.vertices[:, 2] <= bounds[0, 2] + max(0.8, extents[2] * 0.04)]
    return {
        "filename": Path(path).name,
        "faces": int(len(mesh.faces)),
        "verts": int(len(mesh.vertices)),
        "extents_mm": [round(float(v), 4) for v in extents],
        "bounds_min": [round(float(v), 4) for v in bounds[0]],
        "bounds_max": [round(float(v), 4) for v in bounds[1]],
        "watertight": bool(mesh.is_watertight),
        "kind_guess": classify_kind(extents),
        "bottom_span_xy": [
            round(float(bottom[:, 0].max() - bottom[:, 0].min()), 4) if len(bottom) else round(float(extents[0]), 4),
            round(float(bottom[:, 1].max() - bottom[:, 1].min()), 4) if len(bottom) else round(float(extents[1]), 4),
        ],
    }
