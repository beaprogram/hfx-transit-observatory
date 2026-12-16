import pytest
from google.transit import gtfs_realtime_pb2 as gtfs

from hfx_transit.parser import (
    FeedError,
    alert_rows,
    parse_feed,
    trip_update_rows,
    vehicle_position_rows,
)

from .conftest import NOW, add_detour_copy, add_stop, add_trip, new_feed


def test_trip_update_fields():
    message = new_feed()
    add_stop(add_trip(message, "100"), 2, "7605", NOW + 60, 45)
    (row,) = trip_update_rows(message, 900).values()
    assert row["trip_id"] == "100"
    assert row["start_date"] == "20261215"
    assert row["scheduled_arrival_time"] == NOW + 60
    assert row["arrival_time"] == NOW + 105
    assert row["trip_relationship"] == "SCHEDULED"


def test_next_trip_on_a_detoured_bus_is_not_credited_to_the_current_trip():
    message = new_feed()
    add_stop(add_trip(message, "100"), 1, "7605", NOW, 30)
    add_stop(add_detour_copy(message, "100", "100"), 1, "7605", NOW, 30)
    add_stop(add_detour_copy(message, "100", "200"), 1, "7605", NOW + 800, 0)

    rows = trip_update_rows(message, 900)

    by_trip = {row["trip_id"]: row for row in rows.values()}
    assert len(rows) == 2
    assert by_trip["100"]["scheduled_arrival_time"] == NOW
    assert by_trip["100"]["entity_kind"] == "plain"
    assert by_trip["200"]["scheduled_arrival_time"] == NOW + 800
    assert by_trip["200"]["entity_kind"] == "modified_next_trip"


def test_two_buses_on_one_trip_are_both_kept():
    message = new_feed()
    add_stop(add_trip(message, "100", "2721"), 1, "7605", NOW, 30)
    add_stop(add_detour_copy(message, "100", "100", "2999"), 1, "7605", NOW, 98)
    assert len(trip_update_rows(message, 900)) == 2


def test_far_future_stops_are_dropped_and_passed_stops_are_kept():
    message = new_feed()
    update = add_trip(message, "100")
    add_stop(update, 1, "past", NOW - 300, 0)
    add_stop(update, 2, "soon", NOW + 900, 0)
    add_stop(update, 3, "later", NOW + 901, 0)
    assert [r["stop_id"] for r in trip_update_rows(message, 900).values()] == ["past", "soon"]


def test_cancelled_trip_keeps_stops_without_times():
    message = new_feed()
    update = add_trip(message, "100")
    update.trip.schedule_relationship = gtfs.TripDescriptor.CANCELED
    update.stop_time_update.add(
        stop_sequence=1,
        stop_id="2235",
        schedule_relationship=gtfs.TripUpdate.StopTimeUpdate.SKIPPED,
    )
    (row,) = trip_update_rows(message, 900).values()
    assert row["trip_relationship"] == "CANCELED"
    assert row["stop_relationship"] == "SKIPPED"
    assert row["arrival_time"] is None


def test_vehicle_position_fields():
    message = new_feed()
    vehicle = message.entity.add(id="529").vehicle
    vehicle.vehicle.id = "2529"
    vehicle.trip.trip_id = "100"
    vehicle.position.latitude = 44.65
    vehicle.position.longitude = -63.58
    vehicle.timestamp = NOW - 20
    (row,) = vehicle_position_rows(message)
    assert row["vehicle_id"] == "2529"
    assert row["vehicle_timestamp"] == NOW - 20
    assert row["latitude"] == pytest.approx(44.65, abs=1e-4)
    assert row["speed_mps"] is None


def test_alert_keeps_every_affected_route_and_stop():
    message = new_feed()
    alert = message.entity.add(id="179136").alert
    alert.effect = gtfs.Alert.DETOUR
    alert.active_period.add(start=NOW)
    alert.informed_entity.add(route_id="29", stop_id="8823")
    alert.informed_entity.add(route_id="90", stop_id="8823")
    alert.header_text.translation.add(text="Stop Closure", language="en")
    row = alert_rows(message)["179136"]
    assert row["effect"] == "DETOUR"
    assert row["header_text"] == "Stop Closure"
    assert row["active_periods"] == [{"start_time": NOW, "end_time": None}]
    assert [e["route_id"] for e in row["informed_entities"]] == ["29", "90"]


@pytest.mark.parametrize(
    ("content", "reason"),
    [(b"", "empty_response"), (b"<html>Service unavailable</html>", "invalid_feed")],
)
def test_bad_responses_get_a_reason(content, reason):
    with pytest.raises(FeedError) as error:
        parse_feed(content)
    assert error.value.reason == reason
