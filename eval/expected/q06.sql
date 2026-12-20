select
	round(100.0 * count(case when fl.is_completed_listen = true then 1 end) / count(1), 2) as perc_completed
from marts.fct_listens fl
where fl.content_type = 'music';
