select
    city_id,
    reading_at,
    reading_date,
    temperature_2m as temperature_c,
    -- The weather model sometimes overshoots slightly (London had 102% on 2026-01-05). Small
    -- overshoots become 100. Anything above 105 is left alone, so the range test catches it.
    case
        when relative_humidity_2m > 100 and relative_humidity_2m <= 105 then 100
        else relative_humidity_2m
    end as relative_humidity_pct,
    precipitation as precipitation_mm,
    wind_speed_10m as wind_speed_kmh,
    surface_pressure as surface_pressure_hpa,
    loaded_at
from {{ source('raw', 'weather_hourly') }}
