-- dim_listened_tracks: one row per spotify_track_uri, built from fct_listens only (never from the intermediate
-- layer, staging or raw), so it agrees with the fact by construction and adds no new route from the restricted source.
-- Descriptive values come from the most recent listen of the key: largest start_ts, ties by largest listen_id
-- (specs/006-catalog-privacy-check/research.md, R2). listens counts every listen, completed or not.
with typed_listens as (
    select * from {{ ref('fct_listens') }} where content_type = 'music' and spotify_track_uri is not null
),

latest as (
    select
        spotify_track_uri,
        track_name,
        artist_name,
        album_name,
        row_number() over (partition by spotify_track_uri order by start_ts desc, listen_id desc) as recency_rank
    from typed_listens
),

totals as (
    select
        spotify_track_uri,
        min(start_ts) as first_listened_at,
        max(start_ts) as last_listened_at,
        count(*) as listens,
        sum(ms_played) / 3600000.0 as hours_listened
    from typed_listens
    group by spotify_track_uri
)

select
    totals.spotify_track_uri,
    latest.track_name,
    latest.artist_name,
    latest.album_name,
    totals.first_listened_at,
    totals.last_listened_at,
    totals.listens,
    totals.hours_listened
from totals
inner join latest on latest.spotify_track_uri = totals.spotify_track_uri and latest.recency_rank = 1
