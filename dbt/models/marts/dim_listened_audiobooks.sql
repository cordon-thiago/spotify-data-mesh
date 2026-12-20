-- dim_listened_audiobooks: one row per audiobook_uri, built from the intermediate layer (never from staging or
-- raw), so no restricted column can reach it. Key and descriptive values only: listening measures are computed at
-- runtime from fct_listens (ADR 0005). Chapters are not a dimension: a chapter listen counts for its audiobook.
-- The title comes from the most recent listen: largest start_ts, ties by largest listen_id.
-- Same content-type priority as fct_listens: track first, then episode, then audiobook.
with typed_listens as (
    select * from {{ ref('int_streams_deduplicated') }}
    where spotify_track_uri is null and spotify_episode_uri is null and audiobook_uri is not null
),

latest as (
    select
        audiobook_uri,
        audiobook_title,
        row_number() over (partition by audiobook_uri order by start_ts desc, listen_id desc) as recency_rank
    from typed_listens
)

select
    audiobook_uri,
    audiobook_title
from latest
where recency_rank = 1
