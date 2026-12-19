with dates as (
	select generate_series(
	    (select min(local_date) from marts.fct_listens),
	    (select max(local_date) from marts.fct_listens),
	    '1 day'::interval
	)::date as date_gen
)

, month_data as (
	select
		to_char(date_gen, 'YYYYMM') as month,
		coalesce(sum(fl.ms_played)/3600000, 0) as hours_listened		
	from dates d
	left join marts.fct_listens fl
		on fl.local_date = d.date_gen
	group by to_char(date_gen, 'YYYYMM')
)

, final_result as (
	select
		month,
		hours_listened,
		lag(hours_listened) over(order by month) as previous_hours_listened,
		hours_listened - lag(hours_listened) over(order by month) as hours_listened_diff  
	from month_data
	order by hours_listened_diff desc nulls last, month
	limit 1
)

select month, hours_listened, previous_hours_listened, hours_listened_diff
from final_result;