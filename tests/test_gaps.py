from hfx_transit.gaps import (
    FeedHealth,
    classify_stop,
    downtime_gaps,
    explain_restart,
    stop_reason,
)


def test_short_break_is_not_a_gap():
    health = FeedHealth("trip_updates", 90, last_success=1_000)
    health.failed("timeout")
    assert health.succeeded(1_060) is None


def test_gap_has_start_end_and_main_reason():
    health = FeedHealth("trip_updates", 90, last_success=1_000)
    for reason in ("timeout", "dns_error", "dns_error"):
        health.failed(reason)
    gap = health.succeeded(1_196)
    assert (gap["gap_start"], gap["gap_end"], gap["duration_seconds"]) == (1_000, 1_196, 196)
    assert gap["reason"] == "dns_error"
    assert gap["detail"] == "dns_error x2, timeout x1"
    assert health.succeeded(1_226) is None


def test_known_cause_wins_over_poll_errors():
    health = FeedHealth("trip_updates", 90, last_success=0, known_cause="mac_asleep")
    health.failed("dns_error")
    assert health.succeeded(5_000)["reason"] == "mac_asleep"


def test_restart_reasons():
    running = {"status": "running", "updated_at": 1_000, "last_flush_at": 800}
    stopped = {"status": "stopped", "updated_at": 1_000, "stop_reason": "stopped_by_user"}
    marker = {"reason": "ssd_disconnected", "at": 1_010, "data_dir": "/data"}

    assert explain_restart(stopped, {}, "/data", 2_000) == ("stopped_by_user", 1_000)
    assert explain_restart(running, marker, "/data", None) == ("ssd_disconnected", 800)
    assert explain_restart(running, {}, "/data", 2_000) == ("mac_restarted", 800)
    assert explain_restart(running, {}, "/data", 500) == ("unclean_exit", 800)
    # A marker from an older run, or from another data folder, must be ignored.
    assert explain_restart(running, marker | {"at": 10}, "/data", 500)[0] == "unclean_exit"
    assert explain_restart(running, marker, "/other", 500)[0] == "unclean_exit"


def test_only_a_recent_request_makes_it_a_user_stop():
    assert classify_stop({"at": 1_000}, 1_002) == "stopped_by_user"
    assert classify_stop({"at": 1_000}, 9_000) == "terminated"
    assert classify_stop({}, 1_000) == "terminated"


def test_boot_time_tells_a_shutdown_from_a_logout():
    stopped = {"status": "stopped", "updated_at": 1_000, "stop_reason": "terminated"}
    assert stop_reason(stopped, 2_000) == "system_shutdown"
    assert stop_reason(stopped, 500) == "terminated"
    assert stop_reason(stopped, None) == "terminated"
    # A restart after a user stop does not change the reason.
    assert stop_reason(stopped | {"stop_reason": "stopped_by_user"}, 2_000) == "stopped_by_user"
    assert explain_restart(stopped, {}, "/data", 2_000) == ("system_shutdown", 1_000)


def test_downtime_row_covers_stop_to_start():
    heartbeat = {"feeds": {"trip_updates": {"last_success_at": 980}}}
    (row,) = downtime_gaps(heartbeat, "system_shutdown", 1_000, 41_000, {"trip_updates": 90})
    assert (row["gap_start"], row["gap_end"]) == (1_000, 41_000)
    assert row["reason"] == "system_shutdown"
    assert downtime_gaps(heartbeat, "stopped_by_user", 1_000, 1_060, {"trip_updates": 90}) == []


def test_silence_before_the_stop_is_not_blamed_on_the_stop():
    feeds = {"vehicle_positions": {"last_success_at": 1_000, "open_reason": "empty_feed"}}
    before, down = downtime_gaps(
        {"feeds": feeds}, "system_shutdown", 8_000, 41_000, {"vehicle_positions": 90}
    )
    columns = ("gap_start", "gap_end", "reason")
    assert [before[name] for name in columns] == [1_000, 8_000, "empty_feed"]
    assert [down[name] for name in columns] == [8_000, 41_000, "system_shutdown"]
