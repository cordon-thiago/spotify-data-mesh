-- Nullable booleans stay nullable (constitution III, FR-004): the number of nulls in staging must equal the
-- number in the raw table for each of the four flags. Returns one row per flag that differs; no row = pass.
with source_nulls as (
    select
        count(*) filter (where shuffle is null) as shuffle_nulls,
        count(*) filter (where skipped is null) as skipped_nulls,
        count(*) filter (where "offline" is null) as offline_nulls,
        count(*) filter (where incognito_mode is null) as incognito_mode_nulls
    from {{ source('spotify', 'spotify_streams') }}
),

staged_nulls as (
    select
        count(*) filter (where shuffle is null) as shuffle_nulls,
        count(*) filter (where skipped is null) as skipped_nulls,
        count(*) filter (where "offline" is null) as offline_nulls,
        count(*) filter (where incognito_mode is null) as incognito_mode_nulls
    from {{ ref('stg_spotify__streams') }}
)

select 'shuffle' as flag
from source_nulls cross join staged_nulls
where source_nulls.shuffle_nulls <> staged_nulls.shuffle_nulls
union all
select 'skipped'
from source_nulls cross join staged_nulls
where source_nulls.skipped_nulls <> staged_nulls.skipped_nulls
union all
select 'offline'
from source_nulls cross join staged_nulls
where source_nulls.offline_nulls <> staged_nulls.offline_nulls
union all
select 'incognito_mode'
from source_nulls cross join staged_nulls
where source_nulls.incognito_mode_nulls <> staged_nulls.incognito_mode_nulls
