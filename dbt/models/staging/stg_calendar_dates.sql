select
    static_version,
    service_id,
    {{ gtfs_date('date') }} as service_date,
    case exception_type when '1' then 'added' when '2' then 'removed' end as exception_type
from {{ source('raw', 'calendar_dates') }}
