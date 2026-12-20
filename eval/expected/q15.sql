-- Longest run of days without any listen, between two local dates that have at least one listen.
with dates as (
	select distinct fl.local_date
	from marts.fct_listens fl
)

, gaps as (
	select
		local_date - lag(local_date) over (order by local_date) - 1 as days_without_listen
	from dates
)

select
	max(days_without_listen) as longest_gap_days
from gaps;
