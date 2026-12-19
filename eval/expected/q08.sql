select 
	sum(fl.ms_played)/3600000 as hours_listened
from marts.fct_listens fl
where fl.hour_of_day >= 22 or fl.hour_of_day < 6;