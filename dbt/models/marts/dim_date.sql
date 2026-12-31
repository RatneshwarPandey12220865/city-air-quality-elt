with bounds as (
    select
        min(reading_date) as first_day,
        max(reading_date) as last_day
    from {{ ref('stg_weather') }}
),

days as (
    {{ date_series('(select first_day from bounds)', '(select last_day from bounds)') }}
)

select
    date_day,
    extract(year from date_day) as year,
    extract(month from date_day) as month,
    cast({{ dbt.date_trunc('month', 'date_day') }} as date) as month_start,
    {{ iso_day_of_week('date_day') }} as iso_day_of_week,
    {{ iso_day_of_week('date_day') }} >= 6 as is_weekend
from days
