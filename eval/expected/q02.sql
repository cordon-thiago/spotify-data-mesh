select
	dlt.artist_name, 
	count(distinct fl.listen_id) qt_listens
from marts.fct_listens fl
inner join marts.dim_listened_tracks dlt
	on fl.spotify_track_uri = dlt.spotify_track_uri
group by dlt.artist_name 
order by 2 desc, 1 asc
limit 5;