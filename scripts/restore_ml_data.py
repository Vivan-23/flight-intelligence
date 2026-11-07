"""Restore the split, checksummed ML data archive shipped with this project."""
from __future__ import annotations
import hashlib
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTS = ROOT / "data" / "ml-dataset"
DEST = ROOT / "data" / "gold" / "synthetic"
NAMES = {"train.parquet", "validation.parquet", "test.parquet"}


def digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def main() -> None:
    manifest = json.loads((PARTS / "manifest.json").read_text(encoding="utf-8"))
    if set(manifest["files"]) != NAMES:
        raise ValueError("Unexpected dataset filenames in manifest")
    DEST.mkdir(parents=True, exist_ok=True)
    existing = [name for name in sorted(NAMES) if (DEST / name).exists()]
    if existing:
        raise SystemExit("Refusing to overwrite existing files: " + ", ".join(existing))
    with tempfile.TemporaryDirectory(prefix="flight-ml-", dir=ROOT / "data") as temporary:
        temporary = Path(temporary)
        archive = temporary / "dataset.zip"
        with archive.open("wb") as output:
            for part in manifest["parts"]:
                if Path(part["name"]).name != part["name"]:
                    raise ValueError("Invalid archive part name")
                path = PARTS / part["name"]
                if path.stat().st_size != part["bytes"] or digest(path) != part["sha256"]:
                    raise ValueError(f"Archive part is damaged: {path.name}")
                with path.open("rb") as source:
                    shutil.copyfileobj(source, output, 4 * 1024 * 1024)
        with zipfile.ZipFile(archive) as data:
            if set(data.namelist()) != NAMES or len(data.namelist()) != len(NAMES):
                raise ValueError("Unexpected ZIP contents")
            for name in sorted(NAMES):
                target = temporary / name
                with data.open(name) as source, target.open("wb") as output:
                    shutil.copyfileobj(source, output, 4 * 1024 * 1024)
                expected = manifest["files"][name]
                if target.stat().st_size != expected["bytes"] or digest(target) != expected["sha256"]:
                    raise ValueError(f"Dataset checksum mismatch: {name}")
            for name in sorted(NAMES):
                (temporary / name).replace(DEST / name)
                print(f"Restored {DEST / name}")


if __name__ == "__main__":
    main()
