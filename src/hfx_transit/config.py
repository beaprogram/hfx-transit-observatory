"""Settings for ingestion. Every value can be overridden with an environment variable."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOCAL_TZ = ZoneInfo("America/Halifax")

STATIC_URL = "https://gtfs.halifax.ca/static/google_transit.zip"
REALTIME_URLS = {
    "trip_updates": "https://gtfs.halifax.ca/realtime/TripUpdate/TripUpdates.pb",
    "vehicle_positions": "https://gtfs.halifax.ca/realtime/Vehicle/VehiclePositions.pb",
    "alerts": "https://gtfs.halifax.ca/realtime/Alert/Alerts.pb",
}


def _path(name: str, default: Path) -> Path:
    return Path(os.environ.get(name, str(default))).expanduser().resolve()


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


def _end_at() -> datetime:
    # Service on January 30 runs past midnight, so collection ends at 04:00 the next morning.
    value = datetime.fromisoformat(os.environ.get("HFX_COLLECT_UNTIL", "2027-01-31T04:00:00"))
    return value if value.tzinfo else value.replace(tzinfo=LOCAL_TZ)


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(
        default_factory=lambda: _path("HFX_DATA_DIR", PROJECT_ROOT / "data" / "raw")
    )
    db_path: Path = field(
        default_factory=lambda: _path("HFX_DB_PATH", PROJECT_ROOT / "data" / "warehouse.duckdb")
    )
    log_dir: Path = field(default_factory=lambda: _path("HFX_LOG_DIR", PROJECT_ROOT / "logs"))

    # The exit marker must survive the SSD being unplugged, so it cannot live on the SSD.
    exit_marker: Path = field(
        default_factory=lambda: _path(
            "HFX_EXIT_MARKER", Path("/tmp/hfx-transit-collector-exit.json")
        )
    )

    poll_seconds: int = field(default_factory=lambda: _int("HFX_POLL_SECONDS", 30))
    alerts_poll_seconds: int = field(default_factory=lambda: _int("HFX_ALERTS_POLL_SECONDS", 120))
    flush_seconds: int = field(default_factory=lambda: _int("HFX_FLUSH_SECONDS", 300))
    gap_threshold_seconds: int = field(
        default_factory=lambda: _int("HFX_GAP_THRESHOLD_SECONDS", 90)
    )
    # Estimates further ahead than this are not stored. Only the final estimate is analysed.
    horizon_seconds: int = field(default_factory=lambda: _int("HFX_HORIZON_SECONDS", 900))
    max_backoff_seconds: int = field(default_factory=lambda: _int("HFX_MAX_BACKOFF_SECONDS", 120))
    static_check_seconds: int = field(
        default_factory=lambda: _int("HFX_STATIC_CHECK_SECONDS", 86_400)
    )
    request_timeout_seconds: int = field(
        default_factory=lambda: _int("HFX_REQUEST_TIMEOUT_SECONDS", 15)
    )
    collect_until: datetime = field(default_factory=_end_at)

    @property
    def realtime_dir(self) -> Path:
        return self.data_dir / "realtime"

    @property
    def static_dir(self) -> Path:
        return self.data_dir / "static"

    @property
    def weather_dir(self) -> Path:
        return self.data_dir / "weather"

    @property
    def state_dir(self) -> Path:
        return self.data_dir / "state"

    @property
    def heartbeat_path(self) -> Path:
        return self.state_dir / "heartbeat.json"

    @property
    def stop_request_path(self) -> Path:
        """Written by `make collector-stop`, so a user stop can be told apart from a shutdown."""
        return self.state_dir / "stop_requested.json"

    def poll_interval(self, feed: str) -> int:
        return self.alerts_poll_seconds if feed == "alerts" else self.poll_seconds
