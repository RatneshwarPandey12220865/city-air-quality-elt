-- Every city must have 24 hours for every day in the range. A missing city-day also fails.
select
    c.city_id,
    d.date_day,
    count(f.reading_id) as hours
from {{ ref('dim_city') }} as c
cross join {{ ref('dim_date') }} as d
left join {{ ref('fct_hourly_readings') }} as f
    on f.city_id = c.city_id
    and f.reading_date = d.date_day
group by c.city_id, d.date_day
having count(f.reading_id) <> 24
