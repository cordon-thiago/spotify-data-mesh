-- Each listened dimension must agree with fct_listens (SC-001, SC-002, FR-005): the same set of keys, and per key
-- the same number of listens and hours listened as recomputed from the fact. A key on one side only, or a
-- different total, returns a row; no row = pass. The first column names the dimension.
{% set checks = [
    ('dim_listened_tracks', 'spotify_track_uri', 'music'),
    ('dim_listened_episodes', 'spotify_episode_uri', 'podcast'),
    ('dim_listened_audiobooks', 'audiobook_uri', 'audiobook'),
] %}

{% for dimension, key, content_type in checks %}
select
    '{{ dimension }}' as dimension,
    coalesce(d.{{ key }}, f.{{ key }}) as item_key
from {{ ref(dimension) }} as d
full outer join (
    select
        {{ key }},
        count(*) as listens,
        sum(ms_played) / 3600000.0 as hours_listened
    from {{ ref('fct_listens') }}
    where content_type = '{{ content_type }}' and {{ key }} is not null
    group by {{ key }}
) as f on d.{{ key }} = f.{{ key }}
where d.{{ key }} is null
    or f.{{ key }} is null
    or d.listens <> f.listens
    or d.hours_listened <> f.hours_listened
{% if not loop.last %}union all{% endif %}
{% endfor %}
