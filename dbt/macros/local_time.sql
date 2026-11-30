{#
  Local time rules, in one place so the model and its tests use the same expressions.
  Local day and hour dimensions use var local_timezone (Europe/Lisbon) defined in dbt_project.yml. They are computed from the START
  instant of the stream (ts - ms_played), never from the end (spec clarification, FR-008).
#}
{% macro local_start(ts) -%}
    ({{ ts }} at time zone '{{ var("local_timezone") }}')
{%- endmacro %}

{% macro local_date(ts) -%}
    {{ local_start(ts) }}::date
{%- endmacro %}

{% macro local_hour(ts) -%}
    extract(hour from {{ local_start(ts) }})::int
{%- endmacro %}

{# ISO day of week: 1 = Monday ... 7 = Sunday #}
{% macro local_isodow(ts) -%}
    extract(isodow from {{ local_start(ts) }})::int
{%- endmacro %}
