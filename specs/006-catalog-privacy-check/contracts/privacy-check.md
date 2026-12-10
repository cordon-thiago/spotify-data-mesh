# Contract: the privacy check

File: `tests/test_privacy_marts.py`. Runs inside `make test` and so inside `make pr-check` and CI.

## Inputs

1. Every file `contracts/*.odcs.yaml`, read as YAML. For each property: `name`, `classification`. For each schema entry: `physicalName`.
2. The live column list of every schema except `raw`, `pg_catalog` and `information_schema`: `table_schema`, `table_name`, `column_name`, from `information_schema.columns`, as the `owner` role (it sees every table, including one created outside dbt). No row of any table is read.

## Rules (each failure names `marts.<table>.<column>` or `marts.<table>` and the rule, never a value)

| # | Rule | Scope | Failure message shape |
| --- | --- | --- | --- |
| P1 | A column whose name is a restricted property of any contract (the Phase 3 check for `ip_addr`, now read from the contracts) | every schema except `raw` and the model `staging.stg_spotify__streams` | `<schema>.<table>.<column>: restricted in <contract>` |
| P2 | A mart column not listed in its contract (the table-to-contract direction; the contract-to-table direction is in `tests/test_mart_contracts.py`) | `marts` | `marts.<table>.<column>: not in contract` |
| P3 | A mart table with no contract (`physicalName` match) | `marts` | `marts.<table>: no contract` |

Pass: none of P1 to P3 triggers. P1 replaces `test_no_ip_addr_column_past_staging` of Phase 3, which is removed from `tests/test_dbt_project_db.py`: same scan, with the names read from the contracts instead of hard-coded, so the intermediate layer stays covered and no second test checks the same thing. The rules are one pure function over plain data (contracts parsed, table columns), so P2 and the other rules are tested with synthetic inputs and no database; one database test runs the function on the live catalog.

## Skips and exit

Skipped, with the same reasons as the other database tests, when the database settings, the `owner` connection or the `marts` schema are missing. `make pr-check` already fails on any skipped test.

## Red proof (repeatable, rolled back)

| Case | Setup in a transaction, rolled back after | Expected |
| --- | --- | --- |
| baseline | none | pass |
| restricted column | `create table marts.zz_privacy_probe (ip_addr inet)` | P1 and P3, naming the probe table and `ip_addr` |

A table with an ordinary column and no contract is the P3 case of a pure test, not a third database case.

The checkpoint also shows the manual version once: add `ip_addr` to a mart model in a scratch change, build, run the check, revert. See [../quickstart.md](../quickstart.md).

## Out of scope

Row-level scanning for IP-like values, the `agent` role's grants on other schemas (covered by `tests/test_roles_db.py`), semantic-layer columns (Phase 7).
