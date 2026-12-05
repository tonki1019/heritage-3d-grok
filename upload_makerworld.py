#!/usr/bin/env python3
"""CLI: package a converted drawing and attempt a MakerWorld upload."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from heritage_convert.ingest import sha256_file
from heritage_convert.makerworld import run_makerworld_upload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Upload a converted 3D drawing listing to MakerWorld")
    parser.add_argument("drawing", type=Path, help="Path to converted .3mf or .stl")
    parser.add_argument("--title", required=True)
    parser.add_argument("--description", required=True)
    parser.add_argument("--type", dest="upload_type", default="remix", choices=("original", "remix"))
    parser.add_argument("--out", type=Path, default=None, help="Directory for the listing package")
    parser.add_argument("--token", default=None, help="MakerWorld/Bambu bearer token (or MAKERWORLD_TOKEN)")
    parser.add_argument("--photo", action="append", default=[], help="Real print photo (repeatable)")
    parser.add_argument("--chrome", action="store_true", help="Use the logged-in local Chrome tab via CDP")
    parser.add_argument("--cdp", default=None, help="Chrome DevTools URL, default http://127.0.0.1:9222")
    args = parser.parse_args(argv)

    drawing = args.drawing
    before = sha256_file(drawing)
    out = args.out or (drawing.parent / "makerworld_package")
    photos = [Path(p) for p in args.photo]
    package, result = run_makerworld_upload(
        drawing,
        out,
        title=args.title,
        description=args.description,
        upload_type=args.upload_type,
        token=args.token,
        photos=photos or None,
        use_chrome=bool(args.chrome or photos),
        cdp_url=args.cdp,
    )
    after = sha256_file(drawing)
    payload = {
        "package_dir": str(package.package_dir),
        "drawing": str(package.drawing_path),
        "listing": str(package.listing_path),
        "drawing_sha256": package.drawing_sha256,
        "source_sha256_before": before,
        "source_sha256_after": after,
        "source_unchanged": before == after,
        "ok": result.ok,
        "status": result.status,
        "http_status": result.http_status,
        "listing_url": result.listing_url,
        "design_id": result.design_id,
        "endpoint": result.endpoint,
        "photos": [str(p.name) for p in package.photo_paths],
        "body_head": (result.body or "")[:1000],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if before != after:
        return 2
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
