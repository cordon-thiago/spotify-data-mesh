-- Private sessions (incognito_mode = true) are excluded by policy (FR-007). Null and false stay.
-- Returns any private-session row that survived; no row = pass.
select listen_id
from {{ ref('int_streams_deduplicated') }}
where incognito_mode is true
