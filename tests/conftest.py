from __future__ import annotations

import pytest
from google.transit import gtfs_realtime_pb2 as gtfs

from hfx_transit.config import Settings

NOW = 1_797_384_266  # 2026-12-15 21:24:26 in Halifax


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        db_path=tmp_path / "warehouse.duckdb",
        log_dir=tmp_path / "logs",
        exit_marker=tmp_path / "exit.json",
    )


def new_feed(timestamp: int = NOW) -> gtfs.FeedMessage:
    message = gtfs.FeedMessage()
    message.header.gtfs_realtime_version = "2.0"
    message.header.timestamp = timestamp
    return message


def add_stop(update, sequence: int, stop_id: str, scheduled: int, delay: int) -> None:
    stop = update.stop_time_update.add(stop_sequence=sequence, stop_id=stop_id)
    for event in (stop.arrival, stop.departure):
        event.scheduled_time = scheduled
        event.time = scheduled + delay
        event.delay = delay


def add_trip(
    message, trip_id: str, vehicle_id: str = "2721", start_date: str = "20261215"
) -> gtfs.TripUpdate:
    update = message.entity.add(id=trip_id).trip_update
    update.trip.trip_id = trip_id
    update.trip.start_date = start_date
    update.trip.route_id = "1"
    update.vehicle.id = vehicle_id
    return update


def add_detour_copy(
    message, affected_trip: str, actual_trip: str, vehicle_id: str = "2721"
) -> gtfs.TripUpdate:
    """Halifax's second copy of a detoured trip. `actual_trip` owns the stop times."""
    update = message.entity.add(id=affected_trip).trip_update
    update.trip.modified_trip.modifications_id = affected_trip
    update.trip.modified_trip.affected_trip_id = affected_trip
    update.trip.modified_trip.start_date = "20261215"
    update.trip_properties.trip_id = actual_trip
    update.trip_properties.start_date = "20261215"
    update.vehicle.id = vehicle_id
    return update
