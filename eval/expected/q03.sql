select
	count(distinct dlt.artist_name)
from marts.dim_listened_tracks dlt;