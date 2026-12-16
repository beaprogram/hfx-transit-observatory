-- The full bus schedule: one row per service date, trip and stop.
with active_services as (
    select dates.service_date, dates.static_version, calendar.service_id
    from {{ ref('int_service_dates') }} as dates
    inner join {{ ref('stg_calendar') }} as calendar
        on calendar.static_version = dates.static_version
        and dates.service_date between calendar.start_date and calendar.end_date
        and calendar.iso_weekday = isodow(dates.service_date)
    union
    select dates.service_date, dates.static_version, added.service_id
    from {{ ref('int_service_dates') }} as dates
    inner join {{ ref('stg_calendar_dates') }} as added
        on added.static_version = dates.static_version
        and added.service_date = dates.service_date
        and added.exception_type = 'added'
    except
    select dates.service_date, dates.static_version, removed.service_id
    from {{ ref('int_service_dates') }} as dates
    inner join {{ ref('stg_calendar_dates') }} as removed
        on removed.static_version = dates.static_version
        and removed.service_date = dates.service_date
        and removed.exception_type = 'removed'
),

stop_times as (
    select
        *,
        row_number() over trip_order as stop_number,
        count(*) over (partition by static_version, trip_id) as stops_in_trip
    from {{ ref('stg_stop_times') }}
    window trip_order as (partition by static_version, trip_id order by stop_sequence)
)

select
    services.service_date,
    services.static_version,
    trips.route_id,
    trips.direction_id,
    trips.trip_id,
    trips.trip_headsign,
    stop_times.stop_id,
    stop_times.stop_sequence,
    stop_times.is_timepoint,
    case
        when stop_times.stop_number = 1 then 'first'
        when stop_times.stop_number = stop_times.stops_in_trip then 'last'
        else 'middle'
    end as stop_position,
    dates.day_start_epoch + stop_times.arrival_seconds as scheduled_arrival_epoch,
    dates.day_start_epoch + stop_times.departure_seconds as scheduled_departure_epoch,
    -- Only these events can be measured. Earlier ones happened before collection started, and the
    -- buses for later ones may not have arrived yet.
    dates.day_start_epoch + stop_times.departure_seconds
        between dates.collection_start_epoch
        and dates.collection_end_epoch - {{ var('settle_seconds') }} as is_in_collection_window
from active_services as services
inner join {{ ref('int_service_dates') }} as dates on dates.service_date = services.service_date
inner join {{ ref('stg_trips') }} as trips
    on trips.static_version = services.static_version
    and trips.service_id = services.service_id
inner join {{ ref('stg_routes') }} as routes
    on routes.static_version = trips.static_version
    and routes.route_id = trips.route_id
    and routes.route_mode = 'bus'
inner join stop_times
    on stop_times.static_version = trips.static_version
    and stop_times.trip_id = trips.trip_id
