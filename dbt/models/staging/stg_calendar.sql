-- One row per service and weekday on which it normally runs.
select
    static_version,
    service_id,
    {{ gtfs_date('start_date') }} as start_date,
    {{ gtfs_date('end_date') }} as end_date,
    case weekday
        when 'monday' then 1
        when 'tuesday' then 2
        when 'wednesday' then 3
        when 'thursday' then 4
        when 'friday' then 5
        when 'saturday' then 6
        when 'sunday' then 7
    end as iso_weekday
from (
    unpivot {{ source('raw', 'calendar') }}
    on monday, tuesday, wednesday, thursday, friday, saturday, sunday
    into name weekday value runs
)
where runs = '1'
