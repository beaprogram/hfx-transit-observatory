"""Print a short health report for the collector."""

from __future__ import annotations

import os
import time
from datetime import datetime
from pathlib import Path

import duckdb

from .config import LOCAL_TZ, Settings
from .gaps import boot_time, stop_reason
from .storage import read_json


def _age(seconds: float) -> str:
    seconds = max(0, int(seconds))
    if seconds < 120:
        return f"{seconds}s"
    if seconds < 7_200:
        return f"{seconds // 60}m"
    return f"{seconds // 3600}h {seconds % 3600 // 60}m"


def _local(stamp: float) -> str:
    return datetime.fromtimestamp(stamp, LOCAL_TZ).strftime("%Y-%m-%d %H:%M:%S")


def _process_alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _gap_rows(gaps_dir: Path) -> list[tuple]:
    if not any(gaps_dir.glob("collected_date=*/*.parquet")):
        return []
    return duckdb.execute(
        "select feed, gap_start, gap_end, duration_seconds, reason from read_parquet(?) "
        "order by gap_start desc",
        [str(gaps_dir / "collected_date=*" / "*.parquet")],
    ).fetchall()


def print_status(settings: Settings) -> int:
    """Print the report. Returns 0 when the collector is healthy and 1 when it needs attention."""
    heartbeat = read_json(settings.heartbeat_path)
    if not heartbeat:
        print(f"NOT STARTED  No heartbeat in {settings.state_dir}")
        return 1

    now = time.time()
    age = now - heartbeat["updated_at"]
    limit = 2 * settings.request_timeout_seconds * 3 + settings.poll_seconds
    healthy = False
    if heartbeat["status"] == "stopped":
        reason = stop_reason(heartbeat, boot_time())
        print(f"STOPPED      {_local(heartbeat['updated_at'])} ({reason})")
    elif not _process_alive(heartbeat["pid"]):
        print(f"NOT RUNNING  Last heartbeat {_age(age)} ago. See 'Restarting' in the README.")
    elif age > limit:
        print(f"STALLED      pid {heartbeat['pid']}, last heartbeat {_age(age)} ago")
    else:
        healthy = True
        running_for = _age(now - heartbeat["started_at"])
        print(f"RUNNING      pid {heartbeat['pid']}, up {running_for}, heartbeat {_age(age)} ago")
    print(f"Ends         {heartbeat['collect_until']}")
    print(f"Last save    {_local(heartbeat['last_flush_at'])}")

    print("\nFeeds")
    for feed, info in heartbeat["feeds"].items():
        last = info["last_success_at"]
        note = f", {info['consecutive_failures']} failures" if info["consecutive_failures"] else ""
        print(f"  {feed:<18} last data {_age(now - last) + ' ago' if last else 'never'}{note}")

    print("\nStored data")
    for name in ("trip_updates", "vehicle_positions", "alerts", "gaps"):
        files = list((settings.realtime_dir / name).glob("collected_date=*/*.parquet"))
        size = sum(path.stat().st_size for path in files) / 1_000_000
        days = len({path.parent.name for path in files})
        print(f"  {name:<18} {size:8.2f} MB in {len(files)} files, {days} days")

    gaps = _gap_rows(settings.realtime_dir / "gaps")
    trip_gaps = [gap for gap in gaps if gap[0] == "trip_updates"]
    lost = sum(gap[3] for gap in trip_gaps)
    print(f"\nTrip update gaps: {len(trip_gaps)}, total {_age(lost)}")
    for _, start, _, duration, reason in trip_gaps[:5]:
        print(f"  {_local(start)}  {_age(duration):>8}  {reason}")
    return 0 if healthy else 1
