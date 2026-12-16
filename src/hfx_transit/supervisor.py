"""Run the collector in a child process and survive the SSD being unplugged.

The collector's libraries are on the SSD. When the drive disappears, macOS can kill the process with
a bus error the moment it touches library code that was not yet in memory, and Python cannot catch
that. This parent process uses only the standard library, which is on the internal disk. It
stays alive, records why the collector ended, and returns a normal exit code.

Do not import third party packages here.
"""

from __future__ import annotations

import contextlib
import json
import os
import signal
import subprocess
import sys
import syslog
import time

from .config import Settings
from .guard import StorageGuard, StorageUnavailable

EXIT_OK = 0
EXIT_CRASHED = 1
EXIT_ALREADY_RUNNING = 3
# Stopped by a signal that did not come from the user. Not zero, so launchd starts it again, unless
# the Mac is shutting down.
EXIT_TERMINATED = 143
EXIT_STORAGE = 75  # Not zero, so launchd tries again and recovers when the drive returns.

UNMOUNT_SETTLE_SECONDS = 2


def keep_mac_awake() -> None:
    """Prevent idle sleep while this process runs. Closing the lid still puts the Mac to sleep."""
    if sys.platform != "darwin":
        return
    with contextlib.suppress(OSError):
        # -w ties caffeinate to this process, so it ends when the supervisor does.
        subprocess.Popen(
            ["/usr/bin/caffeinate", "-is", "-w", str(os.getpid())],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd="/",
        )


def record_exit(settings: Settings, reason: str, message: str) -> None:
    """Report an exit in places that still work without the SSD.

    The marker in /tmp lets the next start explain the gap. The macOS system log keeps the message,
    because the normal log file is on the missing drive.
    """
    marker = {"reason": reason, "at": time.time(), "data_dir": str(settings.data_dir)}
    with contextlib.suppress(OSError):
        settings.exit_marker.write_text(json.dumps(marker))
    syslog.openlog("hfx-transit-collector")
    syslog.syslog(syslog.LOG_ERR, f"{reason}: {message}")


def explain_exit(code: int, guard: StorageGuard) -> tuple[int, str, str]:
    """Return (exit code, reason, message) for a collector that did not stop cleanly."""
    try:
        guard.check()
    except StorageUnavailable as exc:
        return EXIT_STORAGE, exc.reason, str(exc)
    if code == EXIT_STORAGE:
        return EXIT_STORAGE, "disk_write_error", "The collector could not write. See collector.log."
    ended = f"signal {-code}" if code < 0 else f"exit code {code}"
    return EXIT_CRASHED, "collector_crashed", f"The collector ended with {ended}."


def supervise(settings: Settings, command: list[str] | None = None) -> int:
    """Start the collector, pass on stop requests, and always return an exit code."""
    try:
        guard = StorageGuard(settings.data_dir)
    except StorageUnavailable as exc:
        record_exit(settings, exc.reason, str(exc))
        return EXIT_STORAGE

    keep_mac_awake()
    worker = subprocess.Popen(command or [sys.executable, "-m", "hfx_transit", "collect-worker"])

    def forward(signum: int, _frame) -> None:
        with contextlib.suppress(ProcessLookupError):
            worker.send_signal(signum)

    signal.signal(signal.SIGTERM, forward)
    signal.signal(signal.SIGINT, forward)

    code = worker.wait()
    if code in (EXIT_OK, EXIT_ALREADY_RUNNING, EXIT_TERMINATED):
        return code
    # Give a forced unmount a moment to finish, so the drive is not reported as healthy.
    time.sleep(UNMOUNT_SETTLE_SECONDS)
    exit_code, reason, message = explain_exit(code, guard)
    record_exit(settings, reason, message)
    return exit_code
