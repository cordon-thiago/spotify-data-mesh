-- Content type follows the filled descriptor group (research R5): exactly one of the three URIs is filled and
-- content_type names it. Returns offending rows; none = pass.
select listen_id
from {{ ref('fct_listens') }}
where (
        (spotify_track_uri is not null)::int
        + (spotify_episode_uri is not null)::int
        + (audiobook_uri is not null)::int
    ) <> 1
    or content_type is distinct from case
        when spotify_track_uri is not null then 'music'
        when spotify_episode_uri is not null then 'podcast'
        when audiobook_uri is not null then 'audiobook'
    end
