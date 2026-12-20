-- Denominator: every listen on shuffle. A null skipped flag stays in the denominator (owner's rule, as in q05).
select
	round(100.0 * count(case when fl.skipped = true then 1 end) / count(1), 2) as skipped_rate_on_shuffle
from marts.fct_listens fl
where fl.shuffle = true;
