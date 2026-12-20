-- Artists whose first listen (by local_date) is on or after 2024-03-01, ranked by their number of listens.
with artist_listens as (
	select
		dlt.artist_name,
		count(1) as qt_listens,
		min(fl.local_date) as first_local_date
	from marts.fct_listens fl
	inner join marts.dim_listened_tracks dlt
		on fl.spotify_track_uri = dlt.spotify_track_uri
	group by dlt.artist_name
)

select
	artist_name,
	qt_listens
from artist_listens
where first_local_date >= date '2024-03-01'
order by 2 desc, 1 asc
limit 1;
