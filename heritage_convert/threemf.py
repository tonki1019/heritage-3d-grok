from __future__ import annotations

import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import trimesh


def _transform_12(tx: float = 0.0, ty: float = 0.0, tz: float = 0.0) -> str:
    return f"1 0 0 0 1 0 0 0 1 {tx:.7g} {ty:.7g} {tz:.7g}"


def _mesh_xml(obj_id: int, name: str, mesh: trimesh.Trimesh) -> str:
    verts = "\n".join(
        f'<vertex x="{v[0]:.7g}" y="{v[1]:.7g}" z="{v[2]:.7g}"/>' for v in mesh.vertices
    )
    tris = "\n".join(
        f'<triangle v1="{int(f[0])}" v2="{int(f[1])}" v3="{int(f[2])}"/>' for f in mesh.faces
    )
    return (
        f'<object id="{obj_id}" type="model" name="{escape(name)}">'
        f"<mesh><vertices>{verts}</vertices><triangles>{tris}</triangles></mesh>"
        f"</object>"
    )


def write_original_plus_stand_3mf(
    path: Path,
    original: trimesh.Trimesh,
    stand: trimesh.Trimesh,
    *,
    lift_z: float,
) -> Path:
    """Write a 3MF with unmodified original vertices plus a separate stand.

    *lift_z* is applied only as a 3MF instance transform so original vertex
    numbers in the object mesh stay exactly as given.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    t = _transform_12(0.0, 0.0, lift_z)
    model = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<model unit="millimeter" xml:lang="en-US" '
        'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
        "<resources>"
        f"{_mesh_xml(1, 'original_preserved', original)}"
        f"{_mesh_xml(2, 'practical_stand', stand)}"
        "</resources>"
        "<build>"
        f'<item objectid="1" transform="{t}"/>'
        f'<item objectid="2" transform="{t}"/>'
        "</build></model>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
        "</Relationships>"
    )
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", rels)
        archive.writestr("3D/3dmodel.model", model)
    return path
