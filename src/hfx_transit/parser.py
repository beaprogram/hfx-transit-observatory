"""Turn GTFS-realtime protobuf messages into flat rows."""

from __future__ import annotations

from google.protobuf.message import DecodeError
from google.transit import gtfs_realtime_pb2 as gtfs

TripRel = gtfs.TripDescriptor.ScheduleRelationship
StopRel = gtfs.TripUpdate.StopTimeUpdate.ScheduleRelationship

# When two copies of a trip describe the same bus at the same stop, the lower rank wins.
ENTITY_RANK = {"plain": 0, "modified_same_trip": 1, "modified_next_trip": 2}


class FeedError(ValueError):
    """The response was received but is not a usable feed. `reason` goes to the gaps table."""

    def __init__(self, message: str, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


def _enum_name(enum, value: int) -> str:
    """Name of an enum value. Newer values unknown to this library are kept as numbers."""
    try:
        return enum.Name(value)
    except ValueError:
        return str(value)


def _optional(message, field: str):
    return getattr(message, field) if message.HasField(field) else None


def _english(translated) -> str:
    texts = {t.language.lower(): t.text for t in translated.translation}
    return texts.get("en") or next(iter(texts.values()), "")


def parse_feed(content: bytes) -> gtfs.FeedMessage:
    if not content:
        raise FeedError("The feed returned no bytes", "empty_response")
    message = gtfs.FeedMessage()
    try:
        message.ParseFromString(content)
    except DecodeError as exc:
        raise FeedError(f"The feed is not valid protobuf: {exc}", "invalid_feed") from exc
    if not message.header.timestamp:
        raise FeedError("The feed header has no timestamp", "invalid_feed")
    return message


def _identify_trip(update: gtfs.TripUpdate) -> tuple[str, str, str]:
    """Return (trip_id, start_date, entity_kind) for the trip that the stop times belong to.

    Halifax publishes detoured trips more than once. Some copies carry the stop times of the
    bus's NEXT trip while `modified_trip.affected_trip_id` still names the current one.
    `trip_properties` always names the right trip, so it is read first.
    """
    trip, properties = update.trip, update.trip_properties
    modified = trip.modified_trip
    trip_id = properties.trip_id or trip.trip_id or modified.affected_trip_id
    start_date = properties.start_date or trip.start_date or modified.start_date
    if not trip.HasField("modified_trip"):
        kind = "plain"
    elif modified.affected_trip_id == trip_id:
        kind = "modified_same_trip"
    else:
        kind = "modified_next_trip"
    return trip_id, start_date, kind


def trip_update_rows(message: gtfs.FeedMessage, horizon_seconds: int) -> dict[tuple, dict]:
    """One row per trip, vehicle and stop, for stops due within the horizon or already passed.

    Skipped and cancelled stops have no times and are always kept.
    """
    latest = message.header.timestamp + horizon_seconds
    rows: dict[tuple, dict] = {}
    for entity in message.entity:
        if not entity.HasField("trip_update"):
            continue
        update = entity.trip_update
        trip_id, start_date, kind = _identify_trip(update)
        if not trip_id:
            continue
        trip_relationship = _enum_name(TripRel, update.trip.schedule_relationship)
        vehicle_id = update.vehicle.id
        for stop in update.stop_time_update:
            arrival = _optional(stop, "arrival")
            departure = _optional(stop, "departure")
            arrival_time = arrival.time or None if arrival else None
            departure_time = departure.time or None if departure else None
            expected = departure_time or arrival_time
            if expected is not None and expected > latest:
                continue
            key = (trip_id, start_date, vehicle_id, stop.stop_sequence, stop.stop_id)
            current = rows.get(key)
            if current and ENTITY_RANK[current["entity_kind"]] <= ENTITY_RANK[kind]:
                continue
            rows[key] = {
                "trip_id": trip_id,
                "start_date": start_date,
                "route_id": update.trip.route_id or None,
                "vehicle_id": vehicle_id,
                "entity_kind": kind,
                "trip_relationship": trip_relationship,
                "stop_sequence": stop.stop_sequence,
                "stop_id": stop.stop_id,
                "stop_relationship": _enum_name(StopRel, stop.schedule_relationship),
                "arrival_time": arrival_time,
                "scheduled_arrival_time": arrival.scheduled_time or None if arrival else None,
                "departure_time": departure_time,
                "scheduled_departure_time": departure.scheduled_time or None if departure else None,
            }
    return rows


def vehicle_position_rows(message: gtfs.FeedMessage) -> list[dict]:
    rows = []
    for entity in message.entity:
        if not entity.HasField("vehicle"):
            continue
        vehicle = entity.vehicle
        trip, position = vehicle.trip, vehicle.position
        status = _optional(vehicle, "current_status")
        occupancy = _optional(vehicle, "occupancy_status")
        rows.append(
            {
                "vehicle_id": vehicle.vehicle.id or entity.id,
                "vehicle_timestamp": vehicle.timestamp or message.header.timestamp,
                "feed_timestamp": message.header.timestamp,
                "trip_id": trip.trip_id or trip.modified_trip.affected_trip_id or None,
                "start_date": trip.start_date or trip.modified_trip.start_date or None,
                "route_id": trip.route_id or None,
                "latitude": _optional(position, "latitude"),
                "longitude": _optional(position, "longitude"),
                "bearing": _optional(position, "bearing"),
                "speed_mps": _optional(position, "speed"),
                "current_stop_sequence": _optional(vehicle, "current_stop_sequence"),
                "stop_id": vehicle.stop_id or None,
                "current_status": None
                if status is None
                else _enum_name(gtfs.VehiclePosition.VehicleStopStatus, status),
                "occupancy_status": None
                if occupancy is None
                else _enum_name(gtfs.VehiclePosition.OccupancyStatus, occupancy),
            }
        )
    return rows


def alert_rows(message: gtfs.FeedMessage) -> dict[str, dict]:
    rows = {}
    for entity in message.entity:
        if not entity.HasField("alert"):
            continue
        alert = entity.alert
        rows[entity.id] = {
            "alert_id": entity.id,
            "cause": _enum_name(gtfs.Alert.Cause, alert.cause),
            "effect": _enum_name(gtfs.Alert.Effect, alert.effect),
            "severity": _enum_name(gtfs.Alert.SeverityLevel, alert.severity_level),
            "header_text": _english(alert.header_text),
            "description_text": _english(alert.description_text),
            "active_periods": [
                {"start_time": p.start or None, "end_time": p.end or None}
                for p in alert.active_period
            ],
            "informed_entities": [
                {
                    "route_id": e.route_id or None,
                    "stop_id": e.stop_id or None,
                    "trip_id": e.trip.trip_id or None,
                }
                for e in alert.informed_entity
            ],
        }
    return rows
