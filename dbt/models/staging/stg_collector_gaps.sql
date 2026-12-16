select
    feed,
    gap_start as gap_start_epoch,
    gap_end as gap_end_epoch,
    {{ local_time('gap_start') }} as gap_start_at,
    {{ local_time('gap_end') }} as gap_end_at,
    duration_seconds,
    reason,
    detail
from {{ source('raw', 'collector_gaps') }}
