"""Poll the realtime feeds and append what changed to Parquet, partitioned by date."""

from __future__ import annotations

import fcntl
import logging
import os
import signal
import threading
import time
from collections import defaultdict
from datetime import UTC, datetime

import requests

from . import schemas
from .config import LOCAL_TZ, REALTIME_URLS, Settings
from .gaps import FeedHealth, boot_time, classify_stop, downtime_gaps, explain_restart
from .guard import StorageGuard, StorageUnavailable
from .parser import FeedError, alert_rows, parse_feed, trip_update_rows, vehicle_position_rows
from .static_feed import fetch_static
from .storage import (
    read_json,
    remove_stale_temp_files,
    write_json_atomic,
    write_parquet_atomic,
)
from .supervisor import (
    EXIT_ALREADY_RUNNING,
    EXIT_CRASHED,
    EXIT_OK,
    EXIT_STORAGE,
    EXIT_TERMINATED,
)
from .versions import VersionTracker

log = logging.getLogger(__name__)

MAX_CLOCK_SKEW_SECONDS = 300
SLEEP_THRESHOLD_SECONDS = 30
STATIC_RETRY_SECONDS = 3_600
ALERT_CHECKPOINT_SECONDS = 3_600


def classify_error(exc: Exception) -> str:
    """Short reason code for the gaps table."""
    if isinstance(exc, FeedError):
        return exc.reason
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return f"http_{exc.response.status_code}"
    if isinstance(exc, requests.Timeout):
        return "timeout"
    if isinstance(exc, requests.ConnectionError):
        text = str(exc)
        is_dns = "NameResolutionError" in text or "Failed to resolve" in text
        return "dns_error" if is_dns else "connection_error"
    if isinstance(exc, requests.RequestException):
        return "request_error"
    return "processing_error"


def backoff_seconds(interval: int, failures: int, maximum: int) -> int:
    """Wait the normal interval after the first failure, then double it up to the maximum."""
    return min(interval * 2 ** min(max(failures - 1, 0), 10), max(maximum, interval))


class AlreadyRunning(RuntimeError):
    pass


class Collector:
    def __init__(self, settings: Settings, session: requests.Session | None = None) -> None:
        self.settings = settings
        self.session = session or requests.Session()
        self.guard = StorageGuard(settings.data_dir)
        self.stop_event = threading.Event()
        self.stop_reason = "terminated"
        self.started_at = time.time()

        self.trips = VersionTracker()
        self.alerts = VersionTracker()
        self.vehicle_seen: dict[str, int] = {}
        self.buffers: dict[str, list[dict]] = {name: [] for name in schemas.REALTIME}
        self.rows_written: dict[str, int] = dict.fromkeys(schemas.REALTIME, 0)

        self.health = {
            feed: FeedHealth(
                feed, max(settings.gap_threshold_seconds, 3 * settings.poll_interval(feed))
            )
            for feed in REALTIME_URLS
        }
        self.header_seen: dict[str, int] = dict.fromkeys(REALTIME_URLS, 0)
        self.consecutive_failures: dict[str, int] = dict.fromkeys(REALTIME_URLS, 0)
        self.next_poll: dict[str, float] = dict.fromkeys(REALTIME_URLS, 0.0)
        self.next_static_check = 0.0
        self.last_flush_mono = time.monotonic()
        self.last_flush_at = self.started_at
        self._lock_handle = None

    # Lifecycle

    def run(self) -> int:
        self._acquire_lock()
        self.settings.stop_request_path.unlink(missing_ok=True)
        if time.time() >= self.settings.collect_until.timestamp():
            # The LaunchAgent still starts the collector at every login after the last day.
            log.info("Collection ended at %s, nothing to do", self.settings.collect_until)
            return EXIT_OK
        self._recover_previous_run()
        log.info(
            "Collector started. pid=%s data=%s until=%s",
            os.getpid(),
            self.settings.data_dir,
            self.settings.collect_until.isoformat(),
        )
        wall, mono = time.time(), time.monotonic()
        while not self.stop_event.is_set():
            self.guard.check()
            now_wall, now_mono = time.time(), time.monotonic()
            # The monotonic clock stops while a Mac sleeps and the wall clock does not.
            slept = (now_wall - wall) - (now_mono - mono)
            if slept > SLEEP_THRESHOLD_SECONDS:
                log.warning("The Mac was asleep for about %d seconds", slept)
                for health in self.health.values():
                    health.known_cause = "mac_asleep"
            wall, mono = now_wall, now_mono

            if now_wall >= self.settings.collect_until.timestamp():
                self.stop_reason = "collection_finished"
                break
            for feed in REALTIME_URLS:
                if time.monotonic() >= self.next_poll[feed] and not self.stop_event.is_set():
                    self.poll(feed)
            if time.monotonic() >= self.next_static_check and not self.stop_event.is_set():
                self._check_static()
            if time.monotonic() - self.last_flush_mono >= self.settings.flush_seconds:
                self.flush()
            self._write_heartbeat("running")
            self.stop_event.wait(max(0.5, min(self.next_poll.values()) - time.monotonic()))

        self._finish()
        return EXIT_TERMINATED if self.stop_reason == "terminated" else EXIT_OK

    def request_stop(self, signum: int, _frame) -> None:
        # A shutdown can send the signal twice: from launchd and through the supervisor.
        if self.stop_event.is_set():
            return
        self.stop_reason = (
            "stopped_by_user"
            if signum == signal.SIGINT
            else classify_stop(read_json(self.settings.stop_request_path), time.time())
        )
        self.stop_event.set()

    def _finish(self) -> None:
        self.buffers["trip_updates"] += self.trips.close_all()
        self.buffers["alerts"] += self.alerts.close_all()
        self.flush()
        self._write_heartbeat("stopped")
        log.info(
            "Collector stopped cleanly. reason=%s rows=%s", self.stop_reason, self.rows_written
        )

    def _acquire_lock(self) -> None:
        """Prevent two collectors from writing to the same folder."""
        try:
            self.settings.state_dir.mkdir(parents=True, exist_ok=True)
            self._lock_handle = (self.settings.state_dir / "collector.lock").open("a+")
        except OSError as exc:
            raise self.guard.failure("Opening the lock file", exc) from exc
        try:
            fcntl.flock(self._lock_handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise AlreadyRunning("Another collector is already using this data folder") from exc
        self._lock_handle.truncate(0)
        self._lock_handle.write(str(os.getpid()))
        self._lock_handle.flush()

    def _recover_previous_run(self) -> None:
        removed = remove_stale_temp_files(self.settings.data_dir)
        if removed:
            log.warning("Removed %d unfinished temp files from an earlier run", removed)
        heartbeat = read_json(self.settings.heartbeat_path)
        if not heartbeat:
            return
        reason, data_ended = explain_restart(
            heartbeat,
            read_json(self.settings.exit_marker),
            str(self.settings.data_dir),
            boot_time(),
        )
        log.info("Previous run ended with reason=%s", reason)
        now = time.time()
        thresholds = {feed: health.threshold_seconds for feed, health in self.health.items()}
        rows = downtime_gaps(heartbeat, reason, data_ended, now, thresholds)
        for feed, health in self.health.items():
            health.last_success = heartbeat.get("feeds", {}).get(feed, {}).get("last_success_at")
            logged_until = [row["gap_end"] for row in rows if row["feed"] == feed]
            if logged_until:
                health.accounted_until = max(logged_until)
            elif health.last_success:
                health.accounted_until = min(health.last_success, data_ended or now)
                health.failed(reason)
        # Save the rows now, so they survive even if this run ends before its first regular save.
        if rows:
            self._log_gaps(rows)
            self.flush()
        self._write_heartbeat("running")

    # Polling

    def poll(self, feed: str) -> None:
        interval = self.settings.poll_interval(feed)
        started = time.monotonic()
        try:
            collected = self._fetch_and_store(feed)
        except StorageUnavailable:
            raise
        except Exception as exc:
            # The TLS certificates are on the SSD too, so check the drive before blaming the feed.
            self.guard.check()
            reason = classify_error(exc)
            self.health[feed].failed(reason)
            self.consecutive_failures[feed] += 1
            failures = self.consecutive_failures[feed]
            delay = backoff_seconds(interval, failures, self.settings.max_backoff_seconds)
            log.warning(
                "%s poll failed (%s, %d in a row), next try in %ds: %s",
                feed,
                reason,
                failures,
                delay,
                str(exc)[:200],
                exc_info=reason == "processing_error",
            )
            self.next_poll[feed] = time.monotonic() + delay
            return

        if self.consecutive_failures[feed]:
            log.info("%s recovered after %d failures", feed, self.consecutive_failures[feed])
            self.consecutive_failures[feed] = 0
        self.next_poll[feed] = max(started + interval, time.monotonic() + 1)
        if collected:
            gap = self.health[feed].succeeded(time.time())
            if gap:
                self._log_gaps([gap])

    def _log_gaps(self, rows: list[dict]) -> None:
        self.buffers["gaps"] += rows
        for row in rows:
            log.warning(
                "Gap logged for %s: %ds, reason=%s",
                row["feed"],
                row["duration_seconds"],
                row["reason"],
            )

    def _fetch_and_store(self, feed: str) -> bool:
        """Return True if new data arrived, False if the feed was repeated or empty."""
        response = self.session.get(
            REALTIME_URLS[feed], timeout=self.settings.request_timeout_seconds
        )
        response.raise_for_status()
        message = parse_feed(response.content)
        stamp = message.header.timestamp
        if stamp > time.time() + MAX_CLOCK_SKEW_SECONDS:
            raise FeedError(f"The feed timestamp {stamp} is in the future", "invalid_feed")
        if stamp <= self.header_seen[feed]:
            log.debug("%s has not changed since %s", feed, stamp)
            self.health[feed].failed("feed_not_updating")
            return False
        self.header_seen[feed] = stamp

        if feed == "trip_updates":
            rows = trip_update_rows(message, self.settings.horizon_seconds)
            self.buffers[feed] += self.trips.observe(rows, stamp)
        elif feed == "alerts":
            self.buffers[feed] += self.alerts.observe(alert_rows(message), stamp)
        else:
            self._store_vehicles(vehicle_position_rows(message))

        if not message.entity and feed != "alerts":
            log.warning("%s is valid but contains no records", feed)
            self.health[feed].failed("empty_feed")
            return False
        return True

    def _store_vehicles(self, rows: list[dict]) -> None:
        for row in rows:
            vehicle_id, stamp = row["vehicle_id"], row["vehicle_timestamp"]
            if stamp > self.vehicle_seen.get(vehicle_id, 0):
                self.vehicle_seen[vehicle_id] = stamp
                self.buffers["vehicle_positions"].append(row)

    def _check_static(self) -> None:
        delay = self.settings.static_check_seconds
        try:
            path = fetch_static(self.settings, self.guard, self.session)
            log.info("Static schedule: %s", f"saved {path.name}" if path else "unchanged")
        except StorageUnavailable:
            raise
        except Exception as exc:
            self.guard.check()
            delay = STATIC_RETRY_SECONDS
            log.warning("Static schedule check failed, next try in %ds: %s", delay, str(exc)[:200])
        self.next_static_check = time.monotonic() + delay

    # Writing

    def flush(self) -> None:
        """Write buffered rows. Each dataset and date gets its own new file."""
        self.buffers["alerts"] += self.alerts.checkpoint(
            int(time.time()) - ALERT_CHECKPOINT_SECONDS
        )
        seen_column = {"vehicle_positions": "feed_timestamp", "gaps": "gap_end"}
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        counts = {}
        for name, rows in self.buffers.items():
            by_date: dict[str, list[dict]] = defaultdict(list)
            for row in rows:
                seen = row[seen_column.get(name, "last_seen_at")]
                by_date[datetime.fromtimestamp(seen, LOCAL_TZ).date().isoformat()].append(row)
            for date, date_rows in by_date.items():
                folder = self.settings.realtime_dir / name / f"collected_date={date}"
                dest = folder / f"part-{stamp}.parquet"
                write_parquet_atomic(date_rows, schemas.REALTIME[name], dest, self.guard)
            counts[name] = len(rows)
            self.rows_written[name] += len(rows)
            rows.clear()
        self.last_flush_mono = time.monotonic()
        self.last_flush_at = time.time()
        log.info("Saved %s", ", ".join(f"{name}={count}" for name, count in counts.items()))

    def _write_heartbeat(self, status: str) -> None:
        now = time.time()
        payload = {
            "status": status,
            "stop_reason": self.stop_reason if status == "stopped" else None,
            "pid": os.getpid(),
            "started_at": self.started_at,
            "updated_at": now,
            "last_flush_at": self.last_flush_at,
            "collect_until": self.settings.collect_until.isoformat(),
            "rows_written": self.rows_written,
            "feeds": {
                feed: {
                    "last_success_at": health.last_success,
                    "accounted_until": health.accounted_until,
                    "open_reason": health.reason(),
                    "consecutive_failures": self.consecutive_failures[feed],
                }
                for feed, health in self.health.items()
            },
        }
        write_json_atomic(payload, self.settings.heartbeat_path, self.guard)


def run_collector(settings: Settings) -> int:
    """Run until stopped. Returns an exit code that the supervisor understands."""
    try:
        collector = Collector(settings)
        signal.signal(signal.SIGTERM, collector.request_stop)
        signal.signal(signal.SIGINT, collector.request_stop)
        return collector.run()
    except AlreadyRunning as exc:
        log.error("%s", exc)
        return EXIT_ALREADY_RUNNING
    except StorageUnavailable as exc:
        log.error("Stopping, storage is unavailable (%s): %s", exc.reason, exc)
        return EXIT_STORAGE
    except Exception:
        log.exception("Stopping after an unexpected error")
        return EXIT_CRASHED
