-- One typed row per raw row. Nothing is removed, deduplicated or converted to local time here.
-- ts is the UTC instant the stream ENDED, so the start is ts minus the milliseconds played.
-- ip_addr is kept (restricted); the intermediate layer drops it.
select
    ts as end_ts,
    ts - ms_played * interval '1 millisecond' as start_ts,
    ms_played,
    platform,
    conn_country,
    ip_addr,
    master_metadata_track_name as track_name,
    master_metadata_album_artist_name as artist_name,
    master_metadata_album_album_name as album_name,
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
    incognito_mode,
    source_file,
    loaded_at
from {{ source('spotify', 'spotify_streams') }}
