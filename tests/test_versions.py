from hfx_transit.versions import VersionTracker


def test_unchanged_rows_are_stored_once_with_the_last_time_seen():
    tracker = VersionTracker()
    for seen_at in (0, 30, 60):
        assert tracker.observe({"a": {"time": 100}}, seen_at) == []
    assert tracker.observe({}, 90) == [{"time": 100, "first_seen_at": 0, "last_seen_at": 60}]


def test_a_change_ends_the_old_version_and_opens_a_new_one():
    tracker = VersionTracker()
    tracker.observe({"a": {"time": 100}}, 0)
    assert tracker.observe({"a": {"time": 130}}, 30) == [
        {"time": 100, "first_seen_at": 0, "last_seen_at": 0}
    ]
    assert tracker.close_all() == [{"time": 130, "first_seen_at": 30, "last_seen_at": 30}]


def test_checkpoint_writes_long_lived_versions_without_closing_them():
    tracker = VersionTracker()
    tracker.observe({"a": {"text": "detour"}}, 1_000)
    assert len(tracker.checkpoint(older_than=500)) == 1
    assert tracker.checkpoint(older_than=500) == []
    tracker.observe({"a": {"text": "detour"}}, 5_000)
    (row,) = tracker.checkpoint(older_than=2_000)
    assert (row["first_seen_at"], row["last_seen_at"]) == (1_000, 5_000)
    assert len(tracker) == 1
