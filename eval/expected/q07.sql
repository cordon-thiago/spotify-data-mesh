select 
	fl.hour_of_day,
	count(1) qt_listens
from marts.fct_listens fl
group by fl.hour_of_day
order by 2 desc
limit 1;