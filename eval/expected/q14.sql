select
	round(avg(fl.ms_played) / 60000.0, 2) as avg_minutes
from marts.fct_listens fl
where fl.is_completed_listen = true;
