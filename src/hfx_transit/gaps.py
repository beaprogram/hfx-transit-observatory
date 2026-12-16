"""Record every period when a feed was not collected, and why."""

from __future__ import annotations

import ctypes
import ctypes.util
import struct
import sys
from collections import Counter
from dataclasses import dataclass, field


@dataclass
class FeedHealth:
    """Follows one feed and produces a gap row when good data returns after a break."""

    feed: str
    threshold_seconds: int
    last_success: float | None = None
    failures: Counter = field(default_factory=Counter)
    # Set at startup, or after the Mac slept. It explains the break better than poll errors do.
    known_cause: str | None = None

    def failed(self, reason: str) -> None:
        self.failures[reason] += 1

    def succeeded(self, now: float) -> dict | None:
        gap = None
        if self.last_success is not None and now - self.last_success > self.threshold_seconds:
            gap = {
                "feed": self.feed,
                "gap_start": int(self.last_success),
                "gap_end": int(now),
                "duration_seconds": int(now) - int(self.last_success),
                "reason": self._reason(),
                "detail": ", ".join(f"{k} x{n}" for k, n in self.failures.most_common()),
            }
        self.last_success = now
        self.failures.clear()
        self.known_cause = None
        return gap

    def _reason(self) -> str:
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


def explain_restart(
    heartbeat: dict, marker: dict, data_dir: str, booted_at: float | None
) -> tuple[str, float | None]:
    """Explain the break before this start. Returns (reason, when complete data ended).

    After a clean stop everything was saved, so the break starts at the stop. After any other exit
    the rows collected since the last flush are lost, so the break starts at that flush.
    """
    if heartbeat.get("status") == "stopped":
        return heartbeat.get("stop_reason") or "stopped_by_user", heartbeat.get("updated_at")
    data_ended = heartbeat.get("last_flush_at")
    heartbeat_at = heartbeat.get("updated_at") or 0
    if marker.get("data_dir") == data_dir and marker.get("at", 0) >= heartbeat_at:
        return marker.get("reason") or "unclean_exit", data_ended
    if booted_at and booted_at > heartbeat_at:
        return "mac_restarted", data_ended
    return "unclean_exit", data_ended
