-- Which cities have the worst air?
with daily as (
    select
        city_id,
        reading_date,
        avg(pm25_ugm3) as pm25_daily_mean
    from {{ ref('fct_hourly_readings') }}
    group by city_id, reading_date
),

by_city as (
    select
        city_id,
        count(*) as days_measured,
        avg(pm25_daily_mean) as pm25_mean,
        max(pm25_daily_mean) as pm25_worst_day,
        -- 15 is the WHO (2021) guideline for a 24-hour mean, in micrograms per cubic metre
        avg(case when pm25_daily_mean > 15 then 1.0 else 0.0 end) as share_days_above_who
    from daily
    group by city_id
)

select
    rank() over (order by b.pm25_mean desc) as pollution_rank,
    c.city_id,
    c.city_name,
    c.country,
    b.days_measured,
    b.pm25_mean,
    b.pm25_worst_day,
    b.share_days_above_who
from by_city as b
inner join {{ ref('dim_city') }} as c on b.city_id = c.city_id
