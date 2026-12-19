select
	(count(case when fl.offline = true then 1 end)::DECIMAL(10,2) / count(1)::DECIMAL(10,2)) * 100 as offline_rate 
from marts.fct_listens fl;