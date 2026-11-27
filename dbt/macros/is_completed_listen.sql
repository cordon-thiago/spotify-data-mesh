{#
  ✍️ OWNER: the completion rule.

  Return a boolean SQL expression that is true when a listen counts as completed, given the columns that hold
  the end reason and the milliseconds played. Rule decided by the owner on 2026-11-26: the end reason is
  'trackdone' AND ms_played is greater than 30000 (exclusive: exactly 30000 is not completed).
  Spec edge case: a null end reason is not completed, and the result must never be null
  (not_null_fct_listens_is_completed_listen). If the rule changes, update the expected values in the unit test
  fct_listens_completion_and_content_type (dbt/models/marts/_marts__unit_tests.yml) and say why in ADR 0003.
#}
{% macro is_completed_listen(reason_end, ms_played) -%}
    case when {{ reason_end }} = 'trackdone' and {{ ms_played }} > 30000 then true else false end
{%- endmacro %}
