"""Download static GTFS schedules, keeping one zip per published version."""

from __future__ import annotations

import hashlib
import io
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import requests

from .config import STATIC_URL, Settings
from .guard import StorageGuard
from .storage import read_json, write_bytes_atomic, write_json_atomic

REQUIRED_FILES = (
    "routes.txt",
    "trips.txt",
    "stops.txt",
    "stop_times.txt",
    "calendar.txt",
    "calendar_dates.txt",
)


def validate(content: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = set(archive.namelist())
            damaged = archive.testzip()
    except zipfile.BadZipFile as exc:
        raise ValueError("The static feed is not a valid zip file") from exc
    if damaged:
        raise ValueError(f"The static feed has a damaged file: {damaged}")
    missing = [name for name in REQUIRED_FILES if name not in names]
    if missing:
        raise ValueError(f"The static feed is missing {', '.join(missing)}")


def fetch_static(
    settings: Settings, guard: StorageGuard, session: requests.Session | None = None
) -> Path | None:
    """Save the current schedule if it is new. Returns the new file, or None if unchanged."""
    state_path = settings.state_dir / "static.json"
    state = read_json(state_path)
    headers = {}
    if state.get("etag") and (settings.static_dir / str(state.get("file"))).is_file():
        headers["If-None-Match"] = state["etag"]
    response = (session or requests).get(STATIC_URL, headers=headers, timeout=(10, 60))
    if response.status_code == 304:
        return None
    response.raise_for_status()
    content = response.content
    validate(content)

    version = hashlib.sha256(content).hexdigest()[:12]
    existing = sorted(settings.static_dir.glob(f"*_{version}.zip"))
    if existing:
        path, is_new = existing[0], False
    else:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        path, is_new = settings.static_dir / f"{stamp}_{version}.zip", True
        write_bytes_atomic(content, path, guard)
    write_json_atomic(
        {"etag": response.headers.get("ETag"), "file": path.name, "version": version},
        state_path,
        guard,
    )
    return path if is_new else None
