-- Source freshness checks when we last loaded. This checks how old the readings are,
-- which catches a job that runs every day but keeps loading the same old date.
select latest
from (select max(reading_date) as latest from {{ ref('fct_hourly_readings') }}) as t
where latest is null
   or latest < cast({{ dbt.dateadd('day', -3, dbt.current_timestamp()) }} as date)
