{{ config(
    partition_by={'field': 'reading_date', 'data_type': 'date'},
    cluster_by=['city_id']
) if target.type == 'bigquery' else config(indexes=[{'columns': ['reading_date', 'city_id']}]) }}

-- One row per city and hour. The inner join cannot hide missing hours, because
-- tests/assert_complete_days.sql checks that every city-day has 24 of them.
select
    {{ dbt.hash(dbt.concat(["w.city_id", "'|'", "cast(" ~ epoch_seconds("w.reading_at") ~ " as " ~ dbt.type_string() ~ ")"])) }}
        as reading_id,
    w.city_id,
    w.reading_date,
    w.reading_at,
    w.temperature_c,
    w.relative_humidity_pct,
    w.precipitation_mm,
    w.wind_speed_kmh,
    w.surface_pressure_hpa,
    a.pm25_ugm3,
    a.pm10_ugm3,
    a.no2_ugm3,
    a.ozone_ugm3,
    a.us_aqi
from {{ ref('stg_weather') }} as w
inner join {{ ref('stg_air_quality') }} as a
    on w.city_id = a.city_id
    and w.reading_at = a.reading_at
