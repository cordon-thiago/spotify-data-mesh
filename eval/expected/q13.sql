-- "On a day" means the local date (Europe/Lisbon), not the UTC date of start_ts. On 2024-08-12 the two differ (4 against 2).
select
	count(1) as qt_listens
from marts.fct_listens fl
where fl.local_date = date '2024-08-12';
