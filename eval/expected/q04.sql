select
	fl.content_type,
	sum(fl.ms_played)/3600000 as hours_listened
from marts.fct_listens fl
group by fl.content_type
order by 2 desc;