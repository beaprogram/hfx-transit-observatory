"""Parquet schemas. All times are UTC epoch seconds, exactly as published by the feed."""

from __future__ import annotations

import pyarrow as pa

TRIP_UPDATES = pa.schema(
    [
        ("trip_id", pa.string()),
        ("start_date", pa.string()),
        ("route_id", pa.string()),
        ("vehicle_id", pa.string()),
        ("entity_kind", pa.string()),
        ("trip_relationship", pa.string()),
        ("stop_sequence", pa.int32()),
        ("stop_id", pa.string()),
        ("stop_relationship", pa.string()),
        ("arrival_time", pa.int64()),
        ("scheduled_arrival_time", pa.int64()),
        ("departure_time", pa.int64()),
        ("scheduled_departure_time", pa.int64()),
        ("first_seen_at", pa.int64()),
        ("last_seen_at", pa.int64()),
    ]
)

VEHICLE_POSITIONS = pa.schema(
    [
        ("vehicle_id", pa.string()),
        ("vehicle_timestamp", pa.int64()),
        ("feed_timestamp", pa.int64()),
        ("trip_id", pa.string()),
        ("start_date", pa.string()),
        ("route_id", pa.string()),
        ("latitude", pa.float64()),
        ("longitude", pa.float64()),
        ("bearing", pa.float32()),
        ("speed_mps", pa.float32()),
        ("current_stop_sequence", pa.int32()),
        ("stop_id", pa.string()),
        ("current_status", pa.string()),
        ("occupancy_status", pa.string()),
    ]
)

ALERTS = pa.schema(
    [
        ("alert_id", pa.string()),
        ("cause", pa.string()),
        ("effect", pa.string()),
        ("severity", pa.string()),
        ("header_text", pa.string()),
        ("description_text", pa.string()),
        (
            "active_periods",
            pa.list_(pa.struct([("start_time", pa.int64()), ("end_time", pa.int64())])),
        ),
        (
            "informed_entities",
            pa.list_(
                pa.struct(
                    [("route_id", pa.string()), ("stop_id", pa.string()), ("trip_id", pa.string())]
                )
            ),
        ),
        ("first_seen_at", pa.int64()),
        ("last_seen_at", pa.int64()),
    ]
)

GAPS = pa.schema(
    [
        ("feed", pa.string()),
        ("gap_start", pa.int64()),
        ("gap_end", pa.int64()),
        ("duration_seconds", pa.int64()),
        ("reason", pa.string()),
        ("detail", pa.string()),
    ]
)

REALTIME = {
    "trip_updates": TRIP_UPDATES,
    "vehicle_positions": VEHICLE_POSITIONS,
    "alerts": ALERTS,
    "gaps": GAPS,
}
