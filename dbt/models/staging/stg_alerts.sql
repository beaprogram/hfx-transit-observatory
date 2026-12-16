-- One row per alert, with its latest content. The same alert is stored again every hour.
select
    alert_id,
    cause,
    effect,
    severity,
    trim(header_text) as header_text,
    trim(description_text) as description_text,
    active_periods,
    informed_entities,
    min(first_seen_at) over (partition by alert_id) as first_seen_epoch,
    last_seen_at as last_seen_epoch
from {{ source('raw', 'rt_alerts') }}
qualify row_number() over (
    partition by alert_id order by last_seen_at desc, first_seen_at desc
) = 1
