with completed as (
	select
		fl.spotify_track_uri,
		count(1) as qt_completed
	from marts.fct_listens fl
	where fl.is_completed_listen = true
		and fl.spotify_track_uri is not null
	group by fl.spotify_track_uri
)

select
	count(1) as qt_tracks
from completed
where qt_completed >= 3;
