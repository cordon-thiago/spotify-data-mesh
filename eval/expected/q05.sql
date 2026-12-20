-- The skipped flag is null for some listens (unknown): they stay in the denominator.
select
	round(100.0 * count(case when fl.skipped = true then 1 end) / count(1), 2) as skipped_rate
from marts.fct_listens fl;
