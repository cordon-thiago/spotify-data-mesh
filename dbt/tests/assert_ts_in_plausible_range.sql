-- Instants must be plausible (FR-011): not before the project's lower bound (var ts_min), not in the future,
-- and the start never after the end. Returns the offending rows; no row = pass.
select
    start_ts,
    end_ts
from {{ ref('stg_spotify__streams') }}
where
    start_ts < '{{ var("ts_min") }}'::timestamptz
    or end_ts < '{{ var("ts_min") }}'::timestamptz
    or end_ts > now() + interval '1 day'
    or start_ts > end_ts
