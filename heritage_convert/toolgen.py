from __future__ import annotations

from pathlib import Path

import numpy as np
import trimesh

from heritage_convert.inspect_mesh import load_mesh
from heritage_convert.stand_params import StandParams
from heritage_convert.threemf import write_original_plus_stand_3mf


def _box(x0, x1, y0, y1, z0, z1) -> trimesh.Trimesh:
    return trimesh.creation.box(
        extents=[x1 - x0, y1 - y0, z1 - z0],
        transform=trimesh.transformations.translation_matrix(
            [(x0 + x1) / 2.0, (y0 + y1) / 2.0, (z0 + z1) / 2.0]
        ),
    )


def defaults_for_mesh(original: trimesh.Trimesh) -> StandParams:
    ext = np.asarray(original.extents, dtype=float)
    params = StandParams()
    params.socket_h = float(np.clip(max(ext[2] * 0.07, 4.0), 4.0, 12.0))
    params.phone_len = float(np.clip(max(ext[0] * 0.45, 16.0), 16.0, 42.0))
    return params.clamp()


def build_socket_stand(original: trimesh.Trimesh, params: StandParams | None = None) -> trimesh.Trimesh:
    """New geometry only. Never boolean/scale/remesh *original*."""
    if params is None:
        params = defaults_for_mesh(original)
    else:
        params = StandParams.from_dict(params.to_dict()).clamp()
    bmin, bmax = np.asarray(original.bounds, dtype=float)
    clear = params.clear
    wall = params.wall
    floor_t = params.floor_t
    socket_h = params.socket_h
    phone_len = params.phone_len if params.include_phone else 0.0
    margin = params.extra_margin

    inner_x0, inner_x1 = bmin[0] - clear, bmax[0] + clear
    inner_y0, inner_y1 = bmin[1] - clear, bmax[1] + clear
    outer_x0, outer_x1 = inner_x0 - wall - margin, inner_x1 + wall + margin
    outer_y0, outer_y1 = inner_y0 - wall - margin, inner_y1 + wall + margin
    z_floor0 = bmin[2] - floor_t
    z_floor1 = bmin[2]
    z_wall1 = bmin[2] + socket_h
    floor_x1 = outer_x1 + phone_len

    parts = [
        _box(outer_x0, floor_x1, outer_y0, outer_y1, z_floor0, z_floor1),
        _box(outer_x0, inner_x0, outer_y0, outer_y1, z_floor1, z_wall1),
        _box(inner_x1, outer_x1, outer_y0, outer_y1, z_floor1, z_wall1),
        _box(inner_x0, inner_x1, outer_y0, inner_y0, z_floor1, z_wall1),
        _box(inner_x0, inner_x1, inner_y1, outer_y1, z_floor1, z_floor1 + min(3.0, socket_h * 0.45)),
    ]
    if params.include_phone:
        parts.append(_box(outer_x1, outer_x1 + phone_len, outer_y0, outer_y1, z_floor0, z_floor0 + params.phone_h))
        parts.append(
            _box(
                outer_x1 + phone_len - 3.2,
                outer_x1 + phone_len,
                outer_y0 + 2.0,
                outer_y1 - 2.0,
                z_floor0 + params.phone_h,
                z_floor0 + params.phone_h + params.lip_h,
            )
        )
    if params.include_pen_tray:
        tray_y0 = outer_y1
        tray_y1 = outer_y1 + 14.0
        parts.append(_box(outer_x0, outer_x1, tray_y0, tray_y1, z_floor0, z_floor1 + 8.0))
        parts.append(_box(outer_x0 + 2.0, outer_x0 + 6.0, tray_y0 + 3.0, tray_y1 - 3.0, z_floor1 + 2.0, z_floor1 + 16.0))
        parts.append(_box(outer_x0 + 8.0, outer_x0 + 12.0, tray_y0 + 3.0, tray_y1 - 3.0, z_floor1 + 2.0, z_floor1 + 16.0))
    stand = trimesh.util.concatenate(parts)
    stand.merge_vertices()
    stand.update_faces(stand.nondegenerate_faces())
    stand.remove_unreferenced_vertices()
    trimesh.repair.fix_normals(stand, multibody=True)
    if len(stand.faces) < 8:
        raise RuntimeError("practical stand mesh is empty")
    return stand


def build_practical_tool(frozen_path: Path, dest_3mf: Path, params: StandParams | None = None) -> Path:
    source = load_mesh(frozen_path)
    original = trimesh.Trimesh(
        vertices=np.array(source.vertices, copy=True),
        faces=np.array(source.faces, copy=True),
        process=False,
    )
    stand = build_socket_stand(original, params=params)
    zmin = float(min(original.bounds[0, 2], stand.bounds[0, 2]))
    lift = -zmin if zmin < 0 else 0.0
    return write_original_plus_stand_3mf(dest_3mf, original, stand, lift_z=lift)
