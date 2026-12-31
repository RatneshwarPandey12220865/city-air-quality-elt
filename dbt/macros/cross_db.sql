{# The few places where Postgres and BigQuery need different SQL. #}

{% macro date_series(start_sql, end_sql) %}
    {{ return(adapter.dispatch('date_series')(start_sql, end_sql)) }}
{% endmacro %}

{% macro default__date_series(start_sql, end_sql) %}
    select cast(d as date) as date_day
    from generate_series({{ start_sql }}, {{ end_sql }}, interval '1 day') as d
{% endmacro %}

{% macro bigquery__date_series(start_sql, end_sql) %}
    select date_day
    from unnest(generate_date_array({{ start_sql }}, {{ end_sql }})) as date_day
{% endmacro %}


{# 1 = Monday, 7 = Sunday #}
{% macro iso_day_of_week(column) %}
    {{ return(adapter.dispatch('iso_day_of_week')(column)) }}
{% endmacro %}

{% macro default__iso_day_of_week(column) %}cast(extract(isodow from {{ column }}) as integer){% endmacro %}

{% macro bigquery__iso_day_of_week(column) %}(mod(extract(dayofweek from {{ column }}) + 5, 7) + 1){% endmacro %}


{# Seconds since 1970. Unlike a timestamp cast to text, it ignores the session's timezone. #}
{% macro epoch_seconds(column) %}
    {{ return(adapter.dispatch('epoch_seconds')(column)) }}
{% endmacro %}

{% macro default__epoch_seconds(column) %}cast(extract(epoch from {{ column }}) as bigint){% endmacro %}

{% macro bigquery__epoch_seconds(column) %}unix_seconds({{ column }}){% endmacro %}
