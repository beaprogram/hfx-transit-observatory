"""Record every period when a feed was not collected, and why."""

from __future__ import annotations

import ctypes
import ctypes.util
import struct
import sys
from collections import Counter
from dataclasses import dataclass, field

# A stop request counts as the user's only if it was made this recently.
STOP_REQUEST_MAX_AGE_SECONDS = 120
DOWNTIME_THRESHOLD_SECONDS = 90


def gap_row(feed: str, start: float, end: float, reason: str, detail: str = "") -> dict:
    return {
        "feed": feed,
        "gap_start": int(start),
        "gap_end": int(end),
        "duration_seconds": int(end) - int(start),
        "reason": reason,
        "detail": detail,
    }


@dataclass
class FeedHealth:
    """Follows one feed and produces a gap row when good data returns after a break."""

    feed: str
    threshold_seconds: int
    last_success: float | None = None
    # Everything before this moment is either collected or already in the gaps table. It differs
    # from last_success after a restart, when the downtime was logged but no data has arrived yet.
    accounted_until: float | None = None
    failures: Counter = field(default_factory=Counter)
    # Set after the Mac slept. It explains the break better than poll errors do.
    known_cause: str | None = None

    def failed(self, reason: str) -> None:
        self.failures[reason] += 1

    def succeeded(self, now: float) -> dict | None:
        gap = None
        since = self.last_success if self.accounted_until is None else self.accounted_until
        if since is not None and now - since > self.threshold_seconds:
            detail = ", ".join(f"{k} x{n}" for k, n in self.failures.most_common())
            gap = gap_row(self.feed, since, now, self.reason(), detail)
        self.last_success = self.accounted_until = now
        self.failures.clear()
        self.known_cause = None
        return gap

    def reason(self) -> str:
        """The best explanation for the break that is open right now."""
        if self.known_cause:
            return self.known_cause
        if self.failures:
            return self.failures.most_common(1)[0][0]
        return "collector_stalled"


def boot_time() -> float | None:
    """When this Mac last started, as epoch seconds. Returns None on other systems."""
    if sys.platform != "darwin":
        return None
    libc = ctypes.CDLL(ctypes.util.find_library("c") or "libSystem.dylib")
    buffer = ctypes.create_string_buffer(16)
    size = ctypes.c_size_t(len(buffer))
    if libc.sysctlbyname(b"kern.boottime", buffer, ctypes.byref(size), None, 0) != 0:
        return None
    seconds, microseconds = struct.unpack("qi", buffer.raw[:12])
    return seconds + microseconds / 1_000_000


def classify_stop(request: dict, now: float) -> str:
    """Name the cause of a SIGTERM.

    `make collector-stop` leaves a note just before it stops the job. macOS sends the same signal
    without a note, when it shuts down or the user logs out. Which of those it was is only known at
    the next start, see `stop_reason`.
    """
    age = now - request.get("at", 0)
    return "stopped_by_user" if -5 <= age <= STOP_REQUEST_MAX_AGE_SECONDS else "terminated"


def stop_reason(heartbeat: dict, booted_at: float | None) -> str:
    """The reason for a clean stop, using the boot time to recognise a shutdown."""
    reason = heartbeat.get("stop_reason") or "terminated"
    if reason == "terminated" and booted_at and booted_at > (heartbeat.get("updated_at") or 0):
        return "system_shutdown"
    return reason


def downtime_gaps(
    heartbeat: dict, reason: str, data_ended: float | None, now: float, thresholds: dict[str, int]
) -> list[dict]:
    """Gap rows for the time between two runs.

    A feed can already be silent when the collector stops, for example at night when no bus is
    running. That part gets its own row, so it is not blamed on the stop.
    """
    if not data_ended:
        return []
    rows = []
    for feed, threshold in thresholds.items():
        info = heartbeat.get("feeds", {}).get(feed, {})
        since = info.get("accounted_until") or info.get("last_success_at")
        if since and data_ended - since > threshold:
            earlier = info.get("open_reason") or "unknown"
            rows.append(gap_row(feed, since, data_ended, earlier, "open when the collector ended"))
        if now - data_ended > DOWNTIME_THRESHOLD_SECONDS:
            rows.append(gap_row(feed, data_ended, now, reason, "collector was not running"))
    return rows


def explain_restart(
    heartbeat: dict, marker: dict, data_dir: str, booted_at: float | None
) -> tuple[str, float | None]:
    """Explain the break before this start. Returns (reason, when complete data ended).

    After a clean stop everything was saved, so the break starts at the stop. After any other exit
    the rows collected since the last flush are lost, so the break starts at that flush.
    """
    if heartbeat.get("status") == "stopped":
        return stop_reason(heartbeat, booted_at), heartbeat.get("updated_at")
    data_ended = heartbeat.get("last_flush_at")
    heartbeat_at = heartbeat.get("updated_at") or 0
    if marker.get("data_dir") == data_dir and marker.get("at", 0) >= heartbeat_at:
        return marker.get("reason") or "unclean_exit", data_ended
    if booted_at and booted_at > heartbeat_at:
        return "mac_restarted", data_ended
    return "unclean_exit", data_ended
