# Research: Staging and Listens Fact

Decisions for the plan. Each has the choice, the reason and what was not chosen.

## R1. Is dbt v2 ready for this phase? (ADR 0001 review trigger)

- **Finding (2026-11-22)**: `dbt-oss` 2.0.8 starts, parses a project and reads profiles, but `dbt debug` and `dbt show` stop with `libpq.so.5: cannot open shared object file`. `libpq5` is not installed on this machine and `sudo` asks for a password, so the probe waits until the owner runs `make libpq-check` (R13) once. Nothing else was probed against the database.
- **Unknown until libpq5 is present**: that the experimental adapter supports (a) `at time zone` expressions in models, (b) dbt unit tests, (c) `dbt build` creating views and tables as the `dbt` role, (d) `+schema` configs with the custom schema macro.
- **Probe results (2026-11-25, `dbt-oss` 2.0.8, role `dbt`)**: (a) `at time zone 'Europe/Lisbon'` works (01:30 UTC on the spring change returns 02:30). (b) **dbt unit tests work only with `format: sql`**: with dict or csv inputs the adapter stops with `not yet implemented: PostgreSQL's list_relations_schemas` (it reads the input column types through that function), but inputs and expectations written as SQL run and fail correctly when the expectation is wrong (verified in a probe and on `fct_listens`). With `format: sql` dbt compares every column of the model, so each expectation lists all of them. The two unit tests of the plan are used as planned. (c) `dbt build` first failed: dbt v2 runs `create schema if not exists` before each model and PostgreSQL asks for `CREATE` on the database even when the schema exists. Resolved with option A, chosen by the owner: `GRANT CREATE ON DATABASE ... TO dbt` in `sql/roles.sql`, with two new role tests and a row in the Phase 2 matrix; it opens nothing to `agent` and `raw` stays read-only for `dbt`. After it, views and a test built as `dbt`. The time zone and completion rules are macros (`dbt/macros/local_time.sql`, `dbt/macros/is_completed_listen.sql`) used by `fct_listens`, so the owner's rule is one small file. (d) `+schema: staging` with the schema macro puts views in `staging`, not `staging_staging`.
- **Decision**: the first implementation task is a probe of these four with a throwaway model. Fallbacks, in order: (b) replace the unit test by a singular test over fixed edge-case rows from `sample_data/`; (a) call the conversion through a macro so a change is one place; if (c) or (d) fail, use the ADR 0001 exit path (dbt Core 1.11 with `dbt-postgres`) and record it in ADR 0001's review.
- **Alternative**: skip the probe and write everything first. Rejected: three days of models on a feature the adapter may not have.

## R2. Where does the intermediate layer live?

- **Decision**: in the `staging` schema, as views named `int_*`, through `+schema: staging` on the `intermediate/` folder.
- **Reason**: Phase 2 created `staging`, `marts`, `semantic` and the grants. `dbt` can create in `staging`; `agent` has no grant there, so the intermediate views stay unreadable to the agent, which is the safe side. FR-013 forbids widening what the agent reads and asks for no manual grant.
- **Alternatives**: a new `intermediate` schema (cleaner name, but edits `sql/roles.sql`, its tests and the contract of Phase 2 for no behavior gain); `ephemeral` materialization (no object to inspect, harder to test the dedup).
- **Consequence**: the macro `generate_schema_name` returns the configured schema name as is; without it dbt would name schemas `<target>_<custom>`.

## R3. Profile and credentials

- **Decision**: a committed `dbt/profiles.yml` that reads `POSTGRES_PORT`, `POSTGRES_DB`, `DBT_PASSWORD` through `env_var()`; host `localhost`, user `dbt`, default schema `staging`. Make targets pass `--project-dir dbt --profiles-dir dbt` and already export the `.env` values. `DBT_ALLOW_EXPERIMENTAL_ADAPTERS=true` is already exported by the Makefile.
- **Reason**: no secret in git (gitleaks stays quiet), the same file works for `.env` and `.env.ci` (`ENV_FILE`), nothing in `~/.dbt`.
- **Alternative**: profile in `~/.dbt` (invisible to CI and to a fresh clone).

## R4. Identity key and the ✍️ dedup rule

- **Decision**: `int_streams_deduplicated` defines the identity once, in a marked block: a `keyed` step with the owner's columns, a `listen_id` (md5 of the key columns joined) and `row_number()` over that key to keep one row. `fct_listens` carries `listen_id`. Generic tests `unique` and `not_null` on `listen_id` then prove the rule works.
- **Reason**: the key is used twice (identity and uniqueness test), so one place avoids a test that disagrees with the rule. The test comes first and fails on the 3 duplicates in `sample_data/` and the 12 in the real export until the owner writes the rule (principle VI).
- **Not decided here**: which columns form the key and which copy wins. That is the exercise. Constraint stated in the spec: records that differ in a field outside the key are not removed by accident; the 12 exact copies must go.
- **Alternative**: a surrogate from all columns (would treat `source_file` or `loaded_at` differences as distinct and keep duplicates).

## R5. Content type

- **Decision**: `case` on the filled group: `spotify_track_uri` not null → `music`; `spotify_episode_uri` not null → `podcast`; `audiobook_uri` not null → `audiobook`; otherwise `null`, which the `not_null` and `accepted_values` tests reject. The singular test `assert_content_type_matches_fields` also fails if two groups are filled.
- **Reason**: the real export fills exactly one group per record (findings document) and the file name is unreliable (podcasts sit in the "video" files). The URI is the key of its group, more robust than a name that can be an empty string.
- **Alternative**: use the name fields (empty strings exist, e.g. `episode_show_name`).

## R6. Local time

- **Decision**: `start_ts = ts - ms_played * interval '1 millisecond'`, in staging, as `timestamptz`. In the fact: `local_start = start_ts at time zone <var local_timezone>`, with the variable `local_timezone: Europe/Lisbon` in `dbt_project.yml`; `local_date = local_start::date`, `hour_of_day = extract(hour ...)`, `day_of_week = extract(isodow ...)` (1 = Monday to 7 = Sunday).
- **Reason**: the start instant is the clarified rule; the variable puts the zone in one place; ISO numbering is unambiguous and documented in the model description.
- **Alternative**: `dow` (0 = Sunday); easy to misread. Splitting a listen across hours: rejected in clarification.

## R7. Staging: what it keeps

- **Decision**: staging keeps every raw column (including `ip_addr`) renamed to the project's names where they differ, casts what needs casting, and adds `end_ts` (= `ts`) and `start_ts`. `offline_timestamp` stays as a number (the unit mix, seconds against milliseconds, is left alone: audit only, not a curated field).
- **Reason**: spec FR-002 and FR-004: one row per raw row, nothing removed. The restricted column is safe in staging because `agent` has no grant there; the intermediate layer removes it for everything downstream.
- **Alternative**: drop `ip_addr` already in staging (would make the "only door" principle read as the staging layer instead of `int_streams_deduplicated`, against the constitution's wording).

## R8. Tests

| Spec need | Test |
| --- | --- |
| Uniqueness | `unique`, `not_null` on `listen_id` (intermediate and fact) |
| Accepted values | `accepted_values` on `content_type` (music, podcast, audiobook), `not_null` on `content_type`, `hour_of_day` between 0 and 23 (expression test, no package) |
| Nullable booleans | singular `assert_null_booleans_preserved`: the number of null `offline` values in staging equals the raw table (and the same for the other three); accepted values `true`/`false` ignore nulls |
| `ts` range | singular `assert_ts_in_plausible_range`: `start_ts` and `end_ts` between 2008-10-01 and now plus one day |
| One singular test | `assert_content_type_matches_fields` (also the extra singular ones above) |
| Unit tests | Two on `fct_listens` (the second covers the completion rule, `trackdone` and more than 30 s, and content type; see tasks T024, T025). The time zone one: given staging-shaped rows at known UTC instants (winter, summer, the two daylight-saving changes), expect local date and hour in Lisbon; fallback R1 |
| Private sessions | generic `accepted_values: [false]` is wrong (nulls pass, true fails): use a singular test that finds no `incognito_mode = true` in the intermediate view |
| IP and roles | pytest `tests/test_dbt_project_db.py`: no column named like `ip_addr` outside `raw`; `agent` reads `marts.fct_listens` and is denied `staging` and `raw` |

## R9. How `pr-check` runs dbt

- **Decision**: new `make dbt-build` (runs `dbt build` with the project and profile directories); `pr-check` calls it after `load` and before `test-ci`, with `ENV_FILE=.env.ci`. The workflow does not change (libpq5 is handled by `make libpq-check`, R13).
- **Reason**: keeps the 004 rule "the workflow lists no check itself"; tests that read the built tables (pytest) then see them.
- **Alternative**: a second job in the workflow (duplicates database setup and splits the definition of "the checks").

## R10. Lint for the new files

- **Decision**: yamllint covers `dbt/**/*.yml` through the existing hook (one regex change). sqlfluff stays on `sql/` only: Jinja models need the dbt templater, which the experimental v2 setup does not provide; revisit in Phase 4.
- **Alternative**: add the `sqlfluff-templater-dbt` plugin (needs dbt Core classes, conflicts with `dbt-oss`, ADR 0001).

## R11. Documentation of rules (FR-007)

- **Decision**: rules live in model and column `description`s in the YAML files (Phase 4 turns them into contract text) and in ADR 0003 (threshold, incognito exclusion, start-instant rule, content types, time zone), written after the owner picks the dedup key and threshold. `docs/reference/architecture.md` gets the layer description. Constitution gets the PATCH amendment for `content_type`.

## R13. The system library `libpq5`

- **Decision**: `make libpq-check` detects `libpq.so.5` (`ldconfig -p`) and, only when absent, runs `sudo apt-get install -y libpq5`. `make dbt-build` depends on it. Local: the owner types the sudo password once. CI: `ubuntu-latest` has passwordless sudo and usually already has the library, so the target is a no-op or a quick install; the workflow file stays unchanged.
- **Reason**: one path for local and CI, and the workflow keeps listing no check. The library is a system package, so it cannot come from `uv sync`.
- **Alternatives**: (a) reuse the libpq bundled in the `psycopg_binary` wheel through a symlink and `LD_LIBRARY_PATH`: needs no sudo, but the file name carries a hash and version that a psycopg upgrade changes (kept as a fallback if sudo is unavailable); (b) extract the `.deb` into a git-ignored folder without root: may miss system dependencies; (c) a workflow step: leaves local setup manual and splits the definition.
- **Limit**: on a machine without sudo or apt, the target stops with a one-line message and the README points to the fallback (a).

## R12. Safety on the real export

- **Decision**: build and tests run on whatever the local database holds; the real export is loaded only when the owner chooses. Reports of counts and the hand-calculation comparison use aggregates only. `dbt show` and the logs may print rows, so they are not run against the real table, and `dbt/logs/` and `dbt/target/` are ignored (the first is already; the second is added).
