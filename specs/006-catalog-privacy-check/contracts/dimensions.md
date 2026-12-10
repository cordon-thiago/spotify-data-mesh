# Contract: the three dimensions

Guarantees other products and the agent can rely on. Columns and types are in [../data-model.md](../data-model.md); this file lists what must hold.

| Guarantee | Applies to | Checked by |
| --- | --- | --- |
| Key is unique and never null | all three | dbt generic tests |
| One row per distinct key of its content type, no more, no fewer; every listen therefore joins to exactly one row (keys unique, key set equal) | all three | `assert_dimension_facts_match_fact` and the generic `unique` test |
| `listens` and `hours_listened` equal values recomputed from `fct_listens` | all three | `assert_dimension_facts_match_fact` |
| Descriptive values come from the most recent listen, one listen per row | all three | unit tests |
| No podcast or audiobook row in the tracks dimension; artist column only in tracks | tracks, episodes, audiobooks | key filter and column list; contracts |
| No restricted column | all three | `tests/test_privacy_marts.py` |
| Columns, order and types match the contract | all three | `tests/test_mart_contracts.py` |
| `agent` can `SELECT` and nothing more | all three | no new test: default privileges unchanged and already tested in `tests/test_roles_db.py` |

Not guaranteed: completeness of descriptive values (they are nullable), stability of values over time (a later listen can change them), any attribute of a single listen.
