"""Safe writes to a drive that can disappear at any moment."""

from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from .guard import StorageGuard


def _temp_path(dest: Path) -> Path:
    return dest.with_name(f".{dest.name}.tmp")


def _commit(temp: Path, dest: Path) -> None:
    """Force the temp file to disk, then rename it. Readers see all of the file or none of it."""
    with temp.open("rb") as handle:
        os.fsync(handle.fileno())
    temp.replace(dest)


def write_parquet_atomic(
    rows: list[dict], schema: pa.Schema, dest: Path, guard: StorageGuard
) -> None:
    table = pa.Table.from_pylist(rows, schema=schema)
    guard.check()
    temp = _temp_path(dest)
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(table, temp, compression="zstd")
        _commit(temp, dest)
    except OSError as exc:
        with contextlib.suppress(OSError):
            temp.unlink(missing_ok=True)
        raise guard.failure(f"Writing {dest.name}", exc) from exc


def write_bytes_atomic(content: bytes, dest: Path, guard: StorageGuard) -> None:
    guard.check()
    temp = _temp_path(dest)
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        temp.write_bytes(content)
        _commit(temp, dest)
    except OSError as exc:
        with contextlib.suppress(OSError):
            temp.unlink(missing_ok=True)
        raise guard.failure(f"Writing {dest.name}", exc) from exc


def write_json_atomic(payload: dict, dest: Path, guard: StorageGuard) -> None:
    write_bytes_atomic(json.dumps(payload, indent=2).encode(), dest, guard)


def read_json(path: Path) -> dict:
    """Return the JSON object at `path`, or an empty dict if it is missing or unreadable."""
    try:
        payload = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def remove_stale_temp_files(root: Path) -> int:
    """Delete temp files left by a power loss or an unplug. Finished files are never touched."""
    stale = list(root.rglob(".*.tmp"))
    for path in stale:
        path.unlink(missing_ok=True)
    return len(stale)
