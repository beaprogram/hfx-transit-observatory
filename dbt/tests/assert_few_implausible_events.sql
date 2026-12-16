-- Warn if bad data becomes common. The limits may then be wrong, or the feed may have changed.
{{ config(severity='warn') }}
select
    count(*) filter (where event_status = 'implausible') as implausible,
    count(*) filter (where event_status in ('observed', 'implausible')) as measured
from {{ ref('fct_stop_events') }}
having implausible > 0.02 * measured
