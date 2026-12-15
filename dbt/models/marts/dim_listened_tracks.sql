-- dim_listened_tracks: one row per spotify_track_uri, built from the intermediate layer (never from staging or raw),
-- so no restricted column can reach it. Key and descriptive values only: listening measures (listens, hours,
-- first and last listen) are computed at runtime from fct_listens (ADR 0005).
-- Descriptive values come from the most recent listen of the key: largest start_ts, ties by largest listen_id.
with typed_listens as (
    select * from {{ ref('int_streams_deduplicated') }} where spotify_track_uri is not null
),

latest as (
    select
        spotify_track_uri,
        track_name,
        artist_name,
        album_name,
        row_number() over (partition by spotify_track_uri order by start_ts desc, listen_id desc) as recency_rank
    from typed_listens
)

select
    spotify_track_uri,
    track_name,
    artist_name,
    album_name
from latest
where recency_rank = 1
