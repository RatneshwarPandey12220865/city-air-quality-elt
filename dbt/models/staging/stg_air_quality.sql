select
    city_id,
    reading_at,
    reading_date,
    pm2_5 as pm25_ugm3,
    pm10 as pm10_ugm3,
    nitrogen_dioxide as no2_ugm3,
    ozone as ozone_ugm3,
    us_aqi,
    loaded_at
from {{ source('raw', 'air_quality_hourly') }}
