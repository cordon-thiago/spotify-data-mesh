select
	count(distinct coalesce(fl.spotify_track_uri, fl.spotify_episode_uri, fl.audiobook_uri)) as distinct_items
from marts.fct_listens fl;
