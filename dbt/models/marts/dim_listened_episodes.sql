-- dim_listened_episodes: one row per spotify_episode_uri, built from fct_listens only (never from the intermediate
-- layer, staging or raw), so it agrees with the fact by construction and adds no new route from the restricted source.
-- Descriptive values come from the most recent listen of the key: largest start_ts, ties by largest listen_id
-- (specs/006-catalog-privacy-check/research.md, R2). listens counts every listen, completed or not.
with typed_listens as (
    select * from {{ ref('fct_listens') }} where content_type = 'podcast' and spotify_episode_uri is not null
),

latest as (
    select
        spotify_episode_uri,
        episode_name,
        episode_show_name,
        row_number() over (partition by spotify_episode_uri order by start_ts desc, listen_id desc) as recency_rank
    from typed_listens
),

totals as (
    select
        spotify_episode_uri,
        min(start_ts) as first_listened_at,
        max(start_ts) as last_listened_at,
        count(*) as listens,
        sum(ms_played) / 3600000.0 as hours_listened
    from typed_listens
    group by spotify_episode_uri
)

select
    totals.spotify_episode_uri,
    latest.episode_name,
    latest.episode_show_name,
    totals.first_listened_at,
    totals.last_listened_at,
    totals.listens,
    totals.hours_listened
from totals
inner join latest on latest.spotify_episode_uri = totals.spotify_episode_uri and latest.recency_rank = 1
