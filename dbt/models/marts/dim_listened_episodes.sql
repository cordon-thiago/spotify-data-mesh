-- dim_listened_episodes: one row per spotify_episode_uri, built from the intermediate layer (never from staging or
-- raw), so no restricted column can reach it. Key and descriptive values only: listening measures are computed at
-- runtime from fct_listens (ADR 0005).
-- Descriptive values come from the most recent listen of the key: largest start_ts, ties by largest listen_id.
-- Same content-type priority as fct_listens: a listen with a track URI is music, never a podcast.
with typed_listens as (
    select * from {{ ref('int_streams_deduplicated') }}
    where spotify_track_uri is null and spotify_episode_uri is not null
),

latest as (
    select
        spotify_episode_uri,
        episode_name,
        episode_show_name,
        row_number() over (partition by spotify_episode_uri order by start_ts desc, listen_id desc) as recency_rank
    from typed_listens
)

select
    spotify_episode_uri,
    episode_name,
    episode_show_name
from latest
where recency_rank = 1
