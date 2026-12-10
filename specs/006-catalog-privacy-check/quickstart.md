# Quickstart: Listened Catalog and Privacy Check

Prerequisites: Phases 1 to 3 done; Docker running; `.env` set (see `.env.example`); `uv sync` done. Commands use the sample data, which is what CI uses.

## 1. Build the dimensions on the sample database

```bash
make up raw-table roles
make load SOURCE=sample_data
make dbt-build
```

Expected: the three new models build as tables in `marts`; generic, singular and unit tests pass.

## 2. Contracts

```bash
make lint-contract                       # lints every contract in contracts/ (also run by the commit hook)
uv run pytest tests/test_mart_contracts.py -v
```

Expected: five contracts lint clean; for each of the four new contracts, columns, order and types match the table.

## 3. Privacy check, green

```bash
uv run pytest tests/test_privacy_marts.py -v
```

Expected: pass, including the rolled-back red-proof cases (they assert the failure, the test itself passes).

## 4. Manual red proof (checkpoint, shown once)

1. In `dbt/models/marts/fct_listens.sql` add a column named `ip_addr` to the select, for example `null::inet as ip_addr` (the intermediate layer has no such column, so a literal stands in for it). This is a scratch change.
2. `make dbt-build DBT_ARGS="--select fct_listens"`, then `uv run pytest tests/test_privacy_marts.py -v`.
3. Expected: fail naming `marts.fct_listens.ip_addr` and the rule; no value in the output.
4. `git checkout dbt/models/marts/fct_listens.sql`, rebuild, run again: pass.

Never commit the scratch change.

## 5. Everything CI runs

```bash
make pr-check
```

Expected: green, under 60 s in total, owner's database untouched. In CI, on one temporary PR that adds the scratch column, the `checks` status is red with the privacy check named; close that PR without merging.

## 6. Real export, counts only

Rebuild on the real export and record counts only (rows per dimension, sum of listens). No name or URI is printed or committed.

## Checkpoint (Phase 4)

Red proof shown (manual and automated), five contracts lint clean and match the tables, dimensions agree with `fct_listens`, `make pr-check` green.
