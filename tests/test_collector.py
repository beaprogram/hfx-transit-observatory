import json
import time

import pyarrow.parquet as pq
import pytest
import requests

from hfx_transit import collector as module
from hfx_transit.collector import EXIT_STORAGE, Collector, backoff_seconds, run_collector
from hfx_transit.storage import write_json_atomic

from .conftest import add_stop, add_trip, new_feed


class FakeSession:
    """Returns queued feeds in order. An exception in the queue is raised."""

    def __init__(self, *replies) -> None:
        self.replies = list(replies)

    def get(self, _url, **_kwargs):
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        response = requests.Response()
        response.status_code = reply if isinstance(reply, int) else 200
        response._content = b"" if isinstance(reply, int) else reply
        return response


def trip_feed(timestamp: int, delay: int) -> bytes:
    message = new_feed(timestamp)
    add_stop(add_trip(message, "100"), 1, "7605", timestamp, delay)
    return message.SerializeToString()


def saved_rows(settings, name: str) -> list[dict]:
    files = sorted((settings.realtime_dir / name).glob("collected_date=*/*.parquet"))
    return [row for path in files for row in pq.ParquetFile(path).read().to_pylist()]


def test_repeated_feed_is_not_stored_twice(settings):
    now = int(time.time())
    feed = trip_feed(now, 30)
    collector = Collector(settings, FakeSession(feed, feed))
    collector.poll("trip_updates")
    collector.poll("trip_updates")
    assert collector.health["trip_updates"].failures["feed_not_updating"] == 1
    collector._finish()
    (row,) = saved_rows(settings, "trip_updates")
    assert row["first_seen_at"] == row["last_seen_at"] == now


def test_errors_are_survived_and_logged_as_a_gap(settings):
    dns = requests.ConnectionError("NameResolutionError: Failed to resolve host")
    collector = Collector(settings, FakeSession(dns, 503, dns, trip_feed(int(time.time()), 30)))
    collector.health["trip_updates"].last_success = time.time() - 600
    for _ in range(4):
        collector.poll("trip_updates")
    collector._finish()
    (gap,) = saved_rows(settings, "gaps")
    assert gap["reason"] == "dns_error"
    assert gap["detail"] == "dns_error x2, http_503 x1"
    assert gap["duration_seconds"] == pytest.approx(600, abs=3)


def test_empty_feed_is_not_counted_as_data(settings):
    empty = new_feed(int(time.time())).SerializeToString()
    collector = Collector(settings, FakeSession(empty))
    collector.poll("trip_updates")
    assert collector.health["trip_updates"].last_success is None
    assert collector.health["trip_updates"].failures["empty_feed"] == 1


def test_backoff_doubles_up_to_the_maximum():
    assert [backoff_seconds(30, n, 120) for n in (1, 2, 3, 4, 50)] == [30, 60, 120, 120, 120]


def test_unmount_exits_cleanly_and_the_next_start_logs_the_gap(settings, monkeypatch):
    monkeypatch.setattr(module.signal, "signal", lambda *_args: None)
    monkeypatch.setattr(Collector, "_check_static", lambda self: None)

    def drive_vanishes(self, _feed):
        settings.data_dir.rename(settings.data_dir.with_name("unplugged"))
        self.next_poll = dict.fromkeys(self.next_poll, time.monotonic() + 30)

    with monkeypatch.context() as patch:
        patch.setattr(Collector, "poll", drive_vanishes)
        patch.setattr(module, "REALTIME_URLS", {"trip_updates": ""})
        assert run_collector(settings) == EXIT_STORAGE
    assert not settings.data_dir.exists()

    # The drive returns. The heartbeat still says "running", as it would after a real unplug.
    settings.data_dir.with_name("unplugged").rename(settings.data_dir)
    collector = Collector(settings, FakeSession(trip_feed(int(time.time()), 0)))
    lost = time.time() - 900
    marker = {"reason": "ssd_disconnected", "at": lost + 70, "data_dir": str(settings.data_dir)}
    settings.exit_marker.write_text(json.dumps(marker))
    write_json_atomic(
        {
            "status": "running",
            "updated_at": lost + 60,
            "last_flush_at": lost,
            "feeds": {"trip_updates": {"last_success_at": lost + 60}},
        },
        settings.heartbeat_path,
        collector.guard,
    )
    collector._recover_previous_run()
    collector.poll("trip_updates")
    (gap,) = collector.buffers["gaps"]
    assert gap["reason"] == "ssd_disconnected"
    assert gap["gap_start"] == int(lost)
