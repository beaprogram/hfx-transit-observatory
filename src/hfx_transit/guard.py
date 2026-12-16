"""Detect when the drive that holds the data goes away.

Standard library only. The supervisor depends on this module after the drive is gone.
"""

from __future__ import annotations

import os
from pathlib import Path


class StorageUnavailable(RuntimeError):
    """The data folder cannot be used. `reason` is the code written to the gaps table."""

    def __init__(self, message: str, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


def find_mount_point(path: Path) -> Path:
    path = path.resolve()
    while not os.path.ismount(path):
        path = path.parent
    return path


class StorageGuard:
    """Remembers which volume the data folder is on and detects when it goes away.

    Checking only that the path exists is not enough. After an unplug, macOS can leave an empty
    folder under /Volumes, and writes to it would land on the internal disk.
    """

    def __init__(self, root: Path) -> None:
        try:
            root.mkdir(parents=True, exist_ok=True)
            self.root = root
            self.mount_point = find_mount_point(root)
            self.device = root.stat().st_dev
        except OSError as exc:
            raise StorageUnavailable(f"Cannot open {root}: {exc}", "ssd_disconnected") from exc

    def check(self) -> None:
        try:
            same_volume = self.root.stat().st_dev == self.device
            mounted = os.path.ismount(self.mount_point)
        except OSError as exc:
            raise StorageUnavailable(
                f"{self.mount_point} is no longer available: {exc}", "ssd_disconnected"
            ) from exc
        if not (same_volume and mounted):
            raise StorageUnavailable(f"{self.mount_point} was unmounted", "ssd_disconnected")

    def failure(self, action: str, exc: OSError) -> StorageUnavailable:
        """Turn a failed write into the right error: drive gone, or another disk problem."""
        try:
            self.check()
        except StorageUnavailable as gone:
            return gone
        return StorageUnavailable(f"{action} failed: {exc}", "disk_write_error")
