select
    city_id,
    city_name,
    country,
    region,
    latitude,
    longitude
from {{ ref('cities') }}
