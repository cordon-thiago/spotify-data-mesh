{#
  Use the schema named in the model configuration as it is.
  dbt's default would build "<target schema>_<custom schema>" (for example staging_marts), but this project
  already has the layers as schemas (staging, marts) with grants set by sql/roles.sql.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
