{#
  By default dbt names custom schemas "<target_schema>_<custom>" (e.g. STAGING_MARTS).
  This override uses the custom schema name as-is, so models land in
  DIVVY_DB.STAGING and DIVVY_DB.MARTS.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim | upper }}
    {%- endif -%}
{%- endmacro %}
