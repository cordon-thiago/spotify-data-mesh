# Contract: build commands and CI

## Make targets

| Target | What it does | Notes |
| --- | --- | --- |
| `make libpq-check` | does nothing when `libpq.so.5` is already found (`ldconfig -p`); otherwise runs `sudo apt-get install -y libpq5` | prerequisite of `dbt-build`; asks for the sudo password once on a machine without passwordless sudo, and fails with a one-line message if apt or sudo is unavailable |
| `make dbt-build` | `dbt build` (models, tests, unit tests) with `--project-dir dbt --profiles-dir dbt` | depends on `libpq-check`; reads `ENV_FILE` (default `.env`); prints counts, never rows |
| `make pr-check` | existing checks, then `up raw-table roles load`, then `dbt-build`, then `test-ci` | all on the throwaway project `smesh-ci` (port 55432, generated credentials) |

## Profile (`dbt/profiles.yml`)

Host `localhost`, user `dbt`, database `POSTGRES_DB`, port `POSTGRES_PORT`, password `DBT_PASSWORD`, schema `staging`, all from the environment. Nothing secret is committed.

## Order inside `pr-check` and why

1. lint, secret scan (unchanged).
2. start database, apply table and roles, load `sample_data/`.
3. `dbt build` (through `libpq-check`, a no-op on the runner when the library is present): fails the check on any model or test error.
4. `pytest -rs`: includes `tests/test_dbt_project_db.py`, which needs the tables built in step 3. A skipped test still fails the check (existing rule).

## Workflow

No change. The system library is handled by `make libpq-check`, so the workflow stays a thin caller of `make pr-check` and CI and local use share one path (`ubuntu-latest` has passwordless `sudo`). The status name stays `checks`. Permissions and secrets unchanged (read-only token, none).

## Local use

On the existing local database: `make up roles` then `make dbt-build`. On the owner's database this creates and replaces views and the fact in `staging` and `marts`; it never touches `raw`.

`make raw-table` drops and recreates `raw.spotify_streams`, so it is used only on a new or empty database (and by `pr-check`, which runs on its own throwaway database), never on a database that holds data to keep.
