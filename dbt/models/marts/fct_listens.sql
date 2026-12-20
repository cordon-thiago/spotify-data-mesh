-- One row per listen: the curated table the agent reads. Fact of a star schema (ADR 0005): the keys of the three
-- dimensions (the URIs), the measures and the event attributes; every name lives only in its dimension.
-- Built from the intermediate layer only (never from staging or raw), so no restricted column can reach it.
-- Local date, hour and day of week come from the START instant in var local_timezone (macros/local_time.sql).
select
    listen_id,
    start_ts,
    end_ts,
    {{ local_date('start_ts') }} as local_date,
    {{ local_hour('start_ts') }} as hour_of_day,
    {{ local_isodow('start_ts') }} as day_of_week,
    -- Content type follows which descriptor group is filled, never the file name (real export mixes them).
    case
        when spotify_track_uri is not null then 'music'
        when spotify_episode_uri is not null then 'podcast'
        when audiobook_uri is not null then 'audiobook'
    end as content_type,
    ms_played,
    {{ is_completed_listen('reason_end', 'ms_played') }} as is_completed_listen,
    spotify_track_uri,
    spotify_episode_uri,
    audiobook_uri,
    audiobook_chapter_uri,
    platform,
    conn_country,
    reason_start,
    reason_end,
    shuffle,
    skipped,
    "offline",
    incognito_mode
from {{ ref('int_streams_deduplicated') }}
