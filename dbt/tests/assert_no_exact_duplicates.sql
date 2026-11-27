-- No two rows may be identical in every column except the key itself (FR-006). This does not depend on the
-- identity the owner chose for listen_id, so it stays red until real duplicates are gone, whatever the rule.
-- Returns one row per group of identical records; no row = pass.
select count(*) as copies
from {{ ref('int_streams_deduplicated') }}
group by
    end_ts, start_ts, ms_played, platform, conn_country,
    track_name, artist_name, album_name, spotify_track_uri,
    episode_name, episode_show_name, spotify_episode_uri,
    audiobook_title, audiobook_uri, audiobook_chapter_uri, audiobook_chapter_title,
    reason_start, reason_end, shuffle, skipped, "offline", offline_timestamp, incognito_mode
having count(*) > 1
