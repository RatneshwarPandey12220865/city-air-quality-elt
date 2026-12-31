-- How does weather affect the air?
-- Each hour is compared with the mean for the same city in the same month. Without that,
-- "windy hours are cleaner" could just mean that clean cities are windy, or that winter is still.
with readings as (
    select
        f.*,
        avg(f.pm25_ugm3) over (partition by f.city_id, d.month_start) as pm25_expected
    from {{ ref('fct_hourly_readings') }} as f
    inner join {{ ref('dim_date') }} as d on f.reading_date = d.date_day
),

labelled as (
    select
        'wind' as factor,
        case
            when wind_speed_kmh < 5 then '1. calm (under 5 km/h)'
            when wind_speed_kmh < 10 then '2. light (5-10 km/h)'
            when wind_speed_kmh < 20 then '3. moderate (10-20 km/h)'
            else '4. strong (20+ km/h)'
        end as condition_label,
        pm25_ugm3,
        pm25_expected
    from readings

    union all

    select
        'rain' as factor,
        case
            when precipitation_mm < 0.1 then '1. dry'
            when precipitation_mm < 1 then '2. light (under 1 mm/h)'
            else '3. heavier (1+ mm/h)'
        end as condition_label,
        pm25_ugm3,
        pm25_expected
    from readings
)

select
    factor,
    condition_label,
    count(*) as hours,
    avg(pm25_ugm3) as pm25_mean,
    100 * avg(pm25_ugm3 / nullif(pm25_expected, 0) - 1) as pm25_pct_vs_city_month
from labelled
group by factor, condition_label
