"""Build and persist download manifests with per-file SHA-256 checksums."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

SCHEMA_VERSION = "1.0"
MANIFEST_FILENAME = "manifest.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(
    *,
    source: dict,
    output_dir: Path,
    files: list[Path],
    engine: dict,
    ffmpeg: dict,
    task_id: str | None = None,
    created_at: str | None = None,
) -> dict:
    output_dir = output_dir.resolve()
    entries = []
    for path in sorted(set(files), key=lambda p: p.name):
        resolved = path.resolve()
        relative = resolved.relative_to(output_dir)
        if relative.as_posix().casefold() == MANIFEST_FILENAME:
            raise ValueError(
                "output file must not be named manifest.json (case-insensitive)"
            )
        entries.append(
            {
                "path": relative.as_posix(),
                "kind": "media",
                "sizeBytes": resolved.stat().st_size,
                "sha256": sha256_file(resolved),
            }
        )
    return {
        "schemaVersion": SCHEMA_VERSION,
        "taskId": task_id or str(uuid.uuid4()),
        "status": "succeeded",
        "source": source,
        "outputDir": str(output_dir),
        "files": entries,
        "engine": engine,
        "ffmpeg": ffmpeg,
        "createdAt": created_at or datetime.now(UTC).isoformat(timespec="seconds"),
    }


def write_manifest(output_dir: Path, manifest: dict) -> Path:
    output_dir = Path(output_dir).resolve()
    path = output_dir / MANIFEST_FILENAME
    if output_dir.is_dir():
        for entry in output_dir.iterdir():
            if (
                entry.name != MANIFEST_FILENAME
                and entry.name.casefold() == MANIFEST_FILENAME
            ):
                raise ValueError(
                    "output directory contains a case-variant manifest filename"
                )
    path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return path
