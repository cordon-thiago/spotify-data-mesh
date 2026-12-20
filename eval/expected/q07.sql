select
	extract(hour from fl.start_ts at time zone 'UTC')::int as hour_utc,
	count(1) as qt_listens
from marts.fct_listens fl
group by 1
order by 2 desc, 1
limit 1;
