select
	(count(case when is_completed_listen = true then 1 end)::DECIMAL(10,2) / count(1)::DECIMAL(10,2)) * 100 as perc_completed 
from marts.fct_listens fl
where fl.content_type = 'music';