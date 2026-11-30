# Quickstart: validate Phase 3

Prerequisites: Docker, `uv sync`, `.env` from `.env.example`, and `sudo` rights once: `make dbt-build` installs `libpq5` (the system library dbt v2 needs) through `make libpq-check` when it is missing, and asks for your password.

## 1. Sample run (safe, deterministic)

On the existing local database (it already holds the sample; check first that `select count(*) from raw.spotify_streams` is 2,000):

```bash
make up roles        # safe to repeat
make dbt-build
```

Only on a new or empty database, create the table and load the sample first. This drops and recreates `raw.spotify_streams`, so never run it on a database that holds data you want to keep (for example the real export):

```bash
make up raw-table roles load SOURCE=sample_data
```

Expect: 3 models built, all tests and the unit test pass. Counts: staging = raw (2,000); intermediate and fact = 2,000 minus the 3 duplicates minus the private sessions in the sample.

## 2. Tests first (principle VI)

Before the owner writes the two rules, `dbt build` fails on `unique_fct_listens_listen_id` (duplicates still there) and on the completion test. After writing them, it is green. That red-then-green is the exercise.

## 3. Privacy and roles

```bash
uv run pytest tests/test_dbt_project_db.py -rs
```

Expect: no column named like `ip_addr` outside `raw`; as `agent`, `SELECT` on `marts.fct_listens` works and `staging` and `raw` are denied.

## 4. Checkpoint: hours between 22:00 and 06:00 (SC-003)

1. Pick a small set of records (for example 10 sample records around midnight and the daylight-saving dates).
2. By hand: end instant minus `ms_played`, convert to Lisbon time, check whether the hour is 22 to 5, add the hours.
3. Compare with:

```sql
select round(sum(ms_played) / 3600000.0, 4) as hours
from marts.fct_listens
where hour_of_day >= 22 or hour_of_day < 6;
```

restricted to the same records. Expect equal. On the real export the owner does this on the real data and writes only the totals anywhere persistent.

**Result (2026-11-27, synthetic sample, T030): partial by owner decision.** The owner chose not to do the hand calculation. Instead, 14 edge-case records (near 22:00 and 06:00, the daylight-saving changes of 2024-03-31, 2024-10-27 and 2025-03-30, plus one control outside the window) were inspected row by row, comparing raw `ts` and `ms_played` with `fct_listens`. `start_ts = ts - ms_played`, and `hour_of_day` and `local_date` follow the start instant converted to `Europe/Lisbon` in every case (for example a listen starting 21:57 UTC in summer gets hour 22, though it ends after 22:00 UTC). Model total for the 14 records in the window: 0.5463 hours. There is no independent expected total, so SC-003 is met only in this weaker form.

**Result (2026-11-28, T044, SC-001 second clause): run on the real export by owner decision.** `make load SOURCE=data` loaded 7,922 records, `make dbt-build` was green (28 of 28), and only counts were read: 7,922 raw rows, 7,922 staging rows, 7,910 rows in `fct_listens` (12 removed as duplicates), content types music 6,024 and podcast 1,886 (audiobook 0). No value was printed. The local database was then reloaded with the sample (2,000 rows) and `make dbt-build` is green again.

## 5. CI

**Result (2026-11-27, T035):** `make pr-check` green in 21 s (limit 3 minutes, SC-006). The `dbt build` ran on the throwaway database (3 models, 23 tests, 2 unit tests), 169 pytest tests passed with no skip, the owner's `raw.spotify_streams` still has 2000 rows and no new schema or `.env.ci` was left behind.

**Red proof (2026-11-27, T036, SC-005):** with the threshold at `> 30001`, `dbt build` failed on unit test `fct_listens_completion_and_content_type` and the output named the row `just_above` (`is_completed_listen` expected `true`, got `false`). With `local_timezone: UTC`, it failed on `fct_listens_local_time_lisbon` (rows `summer_crosses_midnight`, `spring_after`, `autumn_summer_time`: hour and date shifted) and also on the completion test (`hour_of_day` 13 expected, 12 got). Both files were restored (compared with copies, they are not tracked by git yet) and a full `make dbt-build` is green again (28 of 28).

**Result on GitHub (2026-11-30, T037):** PR #7 pushed; status `checks` green in 49 s (limit 3 minutes, SC-006).

**Red proof on CI (2026-11-30, T037, SC-005):** with the owner's explicit yes, a temporary PR (#8) set the threshold to `> 30001`; `checks` turned red in 52 s and the log named unit test `fct_listens_completion_and_content_type`, row `just_above` (`is_completed_listen` true expected, false got). The PR was closed and its branch deleted, local and remote.

`make pr-check` locally (throwaway database), then the PR: status `checks` green; a deliberately wrong threshold or time zone turns it red with the test named.
