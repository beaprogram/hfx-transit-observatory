-- Every logged break in collection, per feed, with its reason and a broader group for charts.
select
    feed,
    gap_start_at,
    gap_end_at,
    duration_seconds,
    reason,
    case
        when reason in ('stopped_by_user', 'collection_finished') then 'planned_stop'
        when reason in ('system_shutdown', 'terminated', 'mac_asleep', 'mac_restarted')
            then 'laptop_off_or_asleep'
        when reason in ('ssd_disconnected', 'disk_write_error') then 'laptop_away_or_storage'
        when reason in ('dns_error', 'connection_error', 'timeout', 'request_error') then 'network'
        when reason like 'http_%'
            or reason in ('feed_not_updating', 'empty_feed', 'empty_response', 'invalid_feed')
            then 'feed'
        when reason in ('collector_crashed', 'unclean_exit', 'collector_stalled', 'processing_error')
            then 'collector'
        else 'other'
    end as reason_group,
    detail
from {{ ref('stg_collector_gaps') }}
