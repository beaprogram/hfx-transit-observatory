from hfx_transit.gaps import FeedHealth, explain_restart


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
