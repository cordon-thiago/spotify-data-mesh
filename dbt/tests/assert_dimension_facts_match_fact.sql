-- Each listened dimension must have exactly the keys of its content type in fct_listens (FR-005, ADR 0005): a key
-- on one side only returns a row; no row = pass. Dimensions hold no measure any more, so there is no total to
-- compare. The first column names the dimension.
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
    select distinct {{ key }}
    from {{ ref('fct_listens') }}
    where content_type = '{{ content_type }}' and {{ key }} is not null
) as f on d.{{ key }} = f.{{ key }}
where d.{{ key }} is null
    or f.{{ key }} is null
{% if not loop.last %}union all{% endif %}
{% endfor %}
