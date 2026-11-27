-- Hour of day must be 0 to 23 and day of week 1 (Monday) to 7 (Sunday). Returns offending rows; none = pass.
select listen_id
from {{ ref('fct_listens') }}
where hour_of_day not between 0 and 23
    or day_of_week not between 1 and 7
