-- Intermediate layer: the only door from the restricted source to the marts.
--   1. ip_addr (restricted), source_file and loaded_at are left out.
--   2. Duplicates are removed: one row per listen (the owner's rule, see the marked block).
--   3. Private sessions (incognito_mode = true) are excluded; false and null stay.
with kept as (
    select
        row_number() over(partition by start_ts, spotify_track_uri, spotify_episode_uri, audiobook_chapter_uri order by start_ts desc) as rn,
        end_ts,
        start_ts,
        ms_played,
        platform,
        conn_country,
        track_name,
        artist_name,
        album_name,
        spotify_track_uri,
        episode_name,
        episode_show_name,
        spotify_episode_uri,
        audiobook_title,
        audiobook_uri,
        audiobook_chapter_uri,
        audiobook_chapter_title,
        reason_start,
        reason_end,
        shuffle,
        skipped,
        "offline",
        offline_timestamp,
        incognito_mode
    from {{ ref('stg_spotify__streams') }}
    where incognito_mode is not true
),

deduplicated as (
    select
        md5((concat(start_ts, spotify_track_uri, spotify_episode_uri, audiobook_chapter_uri))::text) as listen_id, -- create unique identifier
        end_ts,
        start_ts,
        ms_played,
        platform,
        conn_country,
        track_name,
        artist_name,
        album_name,
        spotify_track_uri,
        episode_name,
        episode_show_name,
        spotify_episode_uri,
        audiobook_title,
        audiobook_uri,
        audiobook_chapter_uri,
        audiobook_chapter_title,
        reason_start,
        reason_end,
        shuffle,
        skipped,
        "offline",
        offline_timestamp,
        incognito_mode
    from kept
    where rn = 1 -- remove duplicity
)

select * from deduplicated
