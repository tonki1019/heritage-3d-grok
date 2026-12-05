from __future__ import annotations

import hashlib
import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FrozenOriginal:
    path: Path
    sha256: str
    nbytes: int
    source_name: str


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def freeze_original(source: Path, dest_dir: Path) -> FrozenOriginal:
    """Copy the uploaded drawing. Never write back to *source*."""
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(source)
    data = source.read_bytes()
    digest = sha256_bytes(data)
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / source.name
    if dest.resolve() == source.resolve():
        raise ValueError("freeze destination must not be the source path")
    dest.write_bytes(data)
    if sha256_file(dest) != digest:
        raise RuntimeError("frozen copy hash mismatch")
    if sha256_file(source) != digest:
        raise RuntimeError("source changed while freezing")
    return FrozenOriginal(path=dest, sha256=digest, nbytes=len(data), source_name=source.name)
