"""Store changes instead of snapshots.

The feed repeats almost every row on every poll. This tracker keeps one open version per key and
releases it when the content changes or the key leaves the feed. `last_seen_at` records the final
poll that still showed that version, which is how the analysis knows how fresh an estimate was.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass


@dataclass
class _Version:
    row: dict
    first_seen_at: int
    last_seen_at: int
    emitted_at: int

    def as_row(self) -> dict:
        return {
            **self.row,
            "first_seen_at": self.first_seen_at,
            "last_seen_at": self.last_seen_at,
        }


class VersionTracker:
    def __init__(self) -> None:
        self._open: dict[Hashable, _Version] = {}

    def __len__(self) -> int:
        return len(self._open)

    def observe(self, rows: dict, seen_at: int) -> list[dict]:
        """Compare one snapshot with the open versions and return the versions that ended."""
        ended = []
        for key in self._open.keys() - rows.keys():
            ended.append(self._open.pop(key).as_row())
        for key, row in rows.items():
            version = self._open.get(key)
            if version is not None and version.row == row:
                version.last_seen_at = seen_at
                continue
            if version is not None:
                ended.append(version.as_row())
            self._open[key] = _Version(row, seen_at, seen_at, 0)
        return ended

    def checkpoint(self, older_than: int) -> list[dict]:
        """Return versions that stay open but were last written before `older_than`.

        Alerts can stay unchanged for weeks. Writing them now and then means a crash cannot lose
        them. The same version may then appear twice, and the later `last_seen_at` wins.
        """
        due = [v for v in self._open.values() if v.emitted_at < older_than]
        for version in due:
            version.emitted_at = version.last_seen_at
        return [version.as_row() for version in due]

    def close_all(self) -> list[dict]:
        rows = [version.as_row() for version in self._open.values()]
        self._open.clear()
        return rows
