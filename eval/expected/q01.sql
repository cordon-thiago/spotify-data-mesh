-- A session starts at the first listen, or when a listen starts more than 30 minutes after the previous listen
-- (ordered by start_ts) ended.
with ordered as (
	select
		fl.start_ts,
		lag(fl.end_ts) over (order by fl.start_ts, fl.listen_id) as previous_end_ts
	from marts.fct_listens fl
)

select
	count(1) as qt_sessions
from ordered
where previous_end_ts is null
	or start_ts - previous_end_ts > interval '30 minutes';
