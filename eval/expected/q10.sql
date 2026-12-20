with dates as (
	select distinct fl.local_date
	from marts.fct_listens fl
)

, day_rn as (
	select
		local_date,
		row_number() over(order by local_date) rn
	from dates
)

, island_keys as (
	select
		local_date,
		rn,
		local_date - rn::int as island_key
	from day_rn
)

, final_result as ( 
	select 
		island_key,
		count(1) qt_days,
		min(local_date) min_local_date,
		max(local_date) max_local_date
	from island_keys
	group by island_key
	order by 2 desc, min(local_date)
	limit 1
)

select 
	qt_days,
	min_local_date,
	max_local_date
from final_result;