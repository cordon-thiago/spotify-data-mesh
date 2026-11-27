---
description: "Task list for Staging and Listens Fact (Phase 3)"
---

# Tasks: Staging and Listens Fact

**Input**: Design documents from `/specs/005-dbt-staging-fct-listens/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md). Phases 0 to 2b complete and merged; `uv sync` done; branch `005-dbt-staging-fct-listens`.

**Tests**: Included. The spec requires them (FR-011, FR-012): generic, singular and unit tests in dbt, plus one pytest module. Tests are written before the model they check and stay red until the model, or the owner's rule, exists.

**Organization**: Tasks are grouped by user story. Paths are relative to the repository root `/home/thiago/GitHub/spotify-data-mesh`. Do not commit, push or open a pull request unless the owner asks.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1 to US4 from spec.md
- **✍️ OWNER**: a learning exercise (constitution VI, FR-015). The assistant does NOT write it. The task tells the assistant to stop, show what the owner must write and where, and wait. The assistant writes it only if the owner explicitly asks.
- Language rule (constitution): all code, comments, config, YAML and docs in English.
- Privacy rule (constitution I and V, spec FR-014): never print, log or commit a value from `data/`. `dbt show`, `dbt run` row output and `psql` selects of rows are not run against the real export; only counts. Never stage `.env`. Use `gitleaks git`, never a scanner over the working tree.
- Database rule: the local database holds the 2,000-row sample. Never run `make raw-table` on it casually (it drops the table). Tasks use `make roles` (safe to repeat) and a row count check instead.
- Docker: if `docker version` fails in WSL, tasks that need the database stop and ask the owner to enable WSL integration. Other tasks continue.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Make targets, project skeleton, ignore rules, and the adapter probe (research R1, R13)

- [X] T001 In `Makefile`, add target `libpq-check`: if `ldconfig -p` lists `libpq.so.5` do nothing; otherwise print one line and run `sudo apt-get install -y libpq5`; if apt or sudo is missing or fails, exit 2 with a one-line message pointing to research R13. Add target `dbt-build` that depends on `libpq-check` and runs `uv run dbt build --project-dir dbt --profiles-dir dbt $(DBT_ARGS)` (the experimental flag is already exported). Add both to `.PHONY` and to `make help`. Do not touch `pr-check` yet (T033)
- [X] T002 [P] Add `dbt/target/` and `dbt/dbt_packages/` to `.gitignore` under the existing "dbt run logs" entry, with a comment. Confirm `git check-ignore dbt/target dbt/logs` lists both
- [X] T003 [P] Create `dbt/dbt_project.yml`: `name: spotify_data_mesh`, `profile: spotify_data_mesh`, `model-paths: ["models"]`, `test-paths: ["tests"]`, `macro-paths: ["macros"]`; `models.spotify_data_mesh`: `staging` as `+materialized: view` and `+schema: staging`, `intermediate` as `+materialized: view` and `+schema: staging` (research R2), `marts` as `+materialized: table` and `+schema: marts`; `vars`: `local_timezone: Europe/Lisbon`, `ts_min: "2008-10-01"`. No password anywhere
- [X] T004 [P] Create `dbt/profiles.yml` for profile `spotify_data_mesh`, target `dev`, type `postgres`, host `localhost`, user `dbt`, `port: "{{ env_var('POSTGRES_PORT') | as_number }}"`, `dbname: "{{ env_var('POSTGRES_DB') }}"`, `password: "{{ env_var('DBT_PASSWORD') }}"`, default schema `staging`, `threads: 2` (research R3). Nothing secret is written; the file is committed
- [X] T005 [P] Create `dbt/macros/generate_schema_name.sql`: macro `generate_schema_name(custom_schema_name, node)` returns `custom_schema_name | trim` when set, otherwise `target.schema` (research R2), with a comment saying why dbt's default prefix is not wanted
- [X] T006 Run `make libpq-check`. If `sudo` asks for a password, stop and ask the owner to type it (or to run `sudo apt install libpq5` themselves). Confirm `ldconfig -p | grep libpq.so.5` lists the library
- [X] T007 Probe the experimental adapter (research R1) with a throwaway project in the scratchpad directory (not in the repository), copying `dbt/macros/generate_schema_name.sql` (T005) and a minimal profile into it: connect as the `dbt` role from `.env` without printing the password; (a) `dbt debug` passes; (b) a view model using `(timestamptz '2026-03-29 01:30:00+00' at time zone 'Europe/Lisbon')` builds and returns `2026-03-29 02:30:00`; (c) `+schema: staging` with the T005 macro creates the view in schema `staging`, not `staging_staging`; (d) a one-model dbt unit test (given/expect) runs. Clean up with `drop view if exists staging.<probe name>` as the owner role. Write the four results (pass or fail, no data) in `research.md` under R1 and, if (b) or (c) fails, stop and ask the owner before the ADR 0001 exit path. If only (d) fails, note in R1 that T025 uses its fallback (a singular test over fixed rows)
- [X] T008 Verify the database state without changing it: container healthy, `select count(*) from raw.spotify_streams` as owner equals 2000 (the sample), and `make roles` ran at some point (role `dbt` exists). If the table is missing or empty, ask the owner before running `make raw-table roles load SOURCE=sample_data`
- [X] T039 Amend `.specify/memory/constitution.md` to 1.0.3 (PATCH) before any model uses `audiobook` (T021, T026): in "Technology and Repository Constraints" naming line, `content_type` values become `music`, `podcast` or `audiobook`; update the version line, "Last Amended" date, and add a short Sync Impact Report comment as the file's governance section requires

**Checkpoint**: `make dbt-build` starts and reports "no models" without a connection error.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: What every user story reads from

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T009 Create `dbt/models/staging/_spotify__sources.yml`: source `spotify` (schema `raw`) with table `spotify_streams`, column descriptions for `ts` ("UTC instant the stream ended"), `ms_played`, `ip_addr` ("Restricted personal data; never leaves staging", as in the table comment) and `incognito_mode`; no freshness block. Run `make dbt-build DBT_ARGS="--select source:spotify.spotify_streams"` or `dbt parse` and confirm it parses

**Checkpoint**: project parses and connects as role `dbt`.

---

## Phase 3: User Story 1 - Typed staging of the raw records (Priority: P1) 🎯 MVP

**Goal**: One typed row per raw row, with `start_ts` and `end_ts`, nothing removed, nulls kept (FR-001 to FR-004).

**Independent Test**: Build staging only. Row count equals the raw table; every `start_ts` equals `end_ts` minus `ms_played`; null booleans unchanged.

### Tests for User Story 1 (write first, they fail until T013)

- [X] T010 [P] [US1] Create `dbt/models/staging/_staging__models.yml` with model `stg_spotify__streams`: description (typed copy of raw, one row per raw row, contains `ip_addr`, not readable by `agent`); columns `end_ts` and `start_ts` with `not_null`; `ms_played` with `not_null`; `shuffle`, `skipped`, `offline`, `incognito_mode` with `accepted_values: [true, false]` and `quote: false` (nulls are allowed by this test, which is the point: "nullable booleans stay nullable"); column descriptions for `start_ts` ("`ts - ms_played`; start of the stream") and `end_ts` ("`ts`; UTC end of the stream")
- [X] T011 [P] [US1] Create `dbt/tests/assert_null_booleans_preserved.sql` (singular test): returns a row for each of `shuffle`, `skipped`, `offline`, `incognito_mode` where the number of nulls in `ref('stg_spotify__streams')` differs from `source('spotify', 'spotify_streams')`; returns nothing when all four match (FR-004)
- [X] T012 [P] [US1] Create `dbt/tests/assert_ts_in_plausible_range.sql` (singular test): returns rows of `stg_spotify__streams` where `start_ts` or `end_ts` is earlier than `var('ts_min')` ("2008-10-01") or later than `now() + interval '1 day'`; also rows where `start_ts > end_ts`

### Implementation for User Story 1

- [X] T013 [US1] Create `dbt/models/staging/stg_spotify__streams.sql`: select every raw column from `{{ source('spotify', 'spotify_streams') }}`; `ts as end_ts`; `ts - ms_played * interval '1 millisecond' as start_ts`; keep `ip_addr`, booleans nullable, `offline_timestamp` as is (research R7); no filter, no distinct. Cast only what needs it. Do not add `ip_addr` handling here
- [X] T014 [US1] Run `make dbt-build DBT_ARGS="--select stg_spotify__streams"`. Expect the model and its tests green. Then as owner run (counts only) `select (select count(*) from raw.spotify_streams) as raw_rows, (select count(*) from staging.stg_spotify__streams) as stg_rows` and confirm they are equal (SC-002), and `select count(*) from staging.stg_spotify__streams where start_ts <> end_ts - ms_played * interval '1 millisecond'` is 0. Confirm as role `dbt` that the build needed no manual grant (FR-013, US1 scenario 4)

**Checkpoint**: staging is green; User Story 1 stands alone.

---

## Phase 4: User Story 2 - No IP, no duplicates, no private sessions (Priority: P1)

**Goal**: The intermediate layer is the only door from raw to marts: no `ip_addr`, one copy per listen, no private sessions (FR-005 to FR-007).

**Independent Test**: Build through the intermediate layer. No IP column; the 3 duplicate copies in the sample are gone; no `incognito_mode = true` row remains.

### Tests for User Story 2 (write first)

- [X] T015 [P] [US2] Create `dbt/models/intermediate/_intermediate__models.yml` with model `int_streams_deduplicated`: description stating the three removals and the private-session policy with its reason (listening in private mode is chosen as private; excluded from curated by default; see ADR 0003, FR-007); column `listen_id` with `unique` and `not_null`; column `incognito_mode` with description "false or null only after this layer". No `ip_addr` column listed
- [X] T016 [P] [US2] Create `dbt/tests/assert_no_private_sessions.sql` (singular test): returns rows of `ref('int_streams_deduplicated')` where `incognito_mode is true` (null and false must stay out of the result)
- [X] T017 [P] [US2] Create `dbt/tests/assert_no_exact_duplicates.sql` (singular test): groups `ref('int_streams_deduplicated')` by every column except `listen_id` and returns groups with `count(*) > 1`. This test does not depend on the owner's key, so it is red while duplicates remain, whatever rule the owner writes

### Implementation for User Story 2

- [X] T018 [US2] Create `dbt/models/intermediate/int_streams_deduplicated.sql` as a skeleton: select from `ref('stg_spotify__streams')` all columns except `ip_addr`, `source_file`, `loaded_at`; filter `incognito_mode is not true` (keeps false and null, FR-007); expose `listen_id`. Put the identity and the choice of surviving row in one clearly marked block `-- ✍️ OWNER: dedup rule` with an inert placeholder that does not deduplicate (for example `listen_id` from a row number, so every row is unique) and a comment listing what the owner must decide: which columns define "the same listen", and which copy is kept when they differ. Run `make dbt-build DBT_ARGS="--select int_streams_deduplicated"`. Expected: `assert_no_exact_duplicates` FAILS with the sample's 3 duplicates; everything else passes. Show this red result to the owner
- [X] T019 [US2] ✍️ OWNER: write the dedup rule in the marked block of `dbt/models/intermediate/int_streams_deduplicated.sql`. Assistant: stop here. Tell the owner the block's location, the two decisions (identity columns; which copy survives) and these hints from the spec: the 3 duplicates in the sample and the 12 extra copies in the real export are exact copies; records that differ in a field outside the key must not be removed by accident; `listen_id` must be a hash of the key columns (data-model); `source_file` and `loaded_at` were dropped so load metadata cannot hide a copy. Write it only if the owner explicitly asks
- [X] T020 [US2] After T019: run `make dbt-build DBT_ARGS="--select +int_streams_deduplicated"`; expect all tests green. Then count (no rows): intermediate count equals staging count minus the duplicates removed minus the private sessions removed (3 duplicates and the sample's private sessions on the sample); report the three numbers (SC-002). Confirm `select count(*) from information_schema.columns where table_schema = 'staging' and table_name = 'int_streams_deduplicated' and column_name = 'ip_addr'` is 0 (SC-004). Also report the counts (no rows) of `incognito_mode` false and null kept in the intermediate layer; both must equal the staging counts for those values (US2 scenario 4)

**Checkpoint**: intermediate is green; Stories 1 and 2 work on their own.

---

## Phase 5: User Story 3 - Listens fact with local time, content type and completion (Priority: P1)

**Goal**: `marts.fct_listens`, one row per listen, with `local_date`, `hour_of_day`, `day_of_week`, `content_type` and `is_completed_listen` (FR-008 to FR-010).

**Independent Test**: Build the fact. Local fields follow `Europe/Lisbon` from the start instant, including both daylight-saving changes; each record has the content type of its filled group; the hour sum between 22:00 and 06:00 matches a hand calculation.

### Tests for User Story 3 (write first)

- [X] T021 [P] [US3] Create `dbt/models/marts/_marts__models.yml` with model `fct_listens`: description (grain: one row per listen after deduplication, private sessions excluded; local fields from the start instant in `Europe/Lisbon`); columns: `listen_id` with `unique`, `not_null`; `content_type` with `not_null` and `accepted_values: ['music', 'podcast', 'audiobook']`; `hour_of_day` with `not_null` only; the range "0 to 23" is checked by the singular test in T022 (no packages are used, so no generic expression test); `day_of_week` described as "ISO, 1 = Monday to 7 = Sunday"; `is_completed_listen` with `not_null` and description "`reason_end = 'trackdone'` and `ms_played > 30000` (owner's rule of 2026-11-26)"; `conn_country` described as confidential; `incognito_mode` described as "false or null in this table"
- [X] T022 [P] [US3] Create `dbt/tests/assert_hour_and_weekday_in_range.sql` (singular): returns rows of `ref('fct_listens')` where `hour_of_day` not between 0 and 23 or `day_of_week` not between 1 and 7
- [X] T023 [P] [US3] Create `dbt/tests/assert_content_type_matches_fields.sql` (singular): returns rows of `ref('fct_listens')` where the number of filled URI groups (`spotify_track_uri`, `spotify_episode_uri`, `audiobook_uri`) is not exactly 1, or where `content_type` does not match the filled group (research R5)
- [X] T024 [US3] In `dbt/models/marts/_marts__unit_tests.yml` (a separate file, so the unit tests do not bury the model properties) add a dbt unit test `fct_listens_local_time_lisbon` on model `fct_listens` that mocks `ref('int_streams_deduplicated')` (only the columns the model reads) and expects `local_date`, `hour_of_day`, `day_of_week` for these `start_ts` instants (UTC to Lisbon, from the data model: winter is UTC+0, summer UTC+1): `2026-01-15 22:30:00+00` gives 2026-01-15, hour 22; `2026-07-01 23:30:00+00` gives 2026-07-02, hour 0; spring change `2026-03-29 00:30:00+00` gives hour 0 and `2026-03-29 01:30:00+00` gives hour 2 (the local hour 1 does not exist); autumn change `2026-10-25 00:30:00+00` gives hour 1 (summer time) and `2026-10-25 01:30:00+00` gives hour 1 (winter time, the hour repeats). Expected `day_of_week` (ISO, 1 = Monday to 7 = Sunday): 2026-01-15 gives 4; 2026-07-02 gives 4; both spring instants (2026-03-29) give 7; both autumn instants (2026-10-25) give 7 (Done as a dbt unit test with `format: sql` inputs and expectations: the adapter fails on dict and csv inputs, see research R1. With this format dbt compares every column of the model, so the expectation lists all of them.)
- [X] T025 [US3] In the same file add a second unit test `fct_listens_completion_and_content_type` with rows (all `trackdone` unless noted) of `ms_played` 0, 29999, 30000 and 30001 expecting `is_completed_listen` false, false, false, true (exactly 30,000 is not completed: the rule is `reason_end = 'trackdone'` and `ms_played > 30000`), a 400000 ms row ending with `fwdbtn` and one with a null end reason both expecting false, and one row per filled URI group expecting `music`, `podcast`, `audiobook`. (Research R1: dict and csv unit-test inputs fail in the adapter; `format: sql` works, so no fallback was needed.) (Done as the unit test `fct_listens_completion_and_content_type`, also `format: sql`; content types are also checked by the singular test `assert_content_type_matches_fields.sql`.)

### Implementation for User Story 3

- [X] T026 [US3] Create `dbt/models/marts/fct_listens.sql` from `ref('int_streams_deduplicated')` only (never staging or raw: constitution I): `local_start = start_ts at time zone '{{ var("local_timezone") }}'`; `local_date`, `hour_of_day` (`extract(hour from local_start)`), `day_of_week` (`extract(isodow from local_start)`) all from `start_ts` (spec FR-008, clarification); `content_type` by `case` on `spotify_track_uri`, `spotify_episode_uri`, `audiobook_uri` not null in that order giving `'music'`, `'podcast'`, `'audiobook'`, otherwise null (research R5); carry `listen_id`, `start_ts`, `end_ts`, `ms_played`, the descriptor columns, `platform`, `conn_country`, `reason_start`, `reason_end` and the four nullable booleans as they are; do not carry `offline_timestamp`. For `is_completed_listen` put a marked line `-- ✍️ OWNER: completion rule` with the inert placeholder `null::boolean as is_completed_listen` (The completion rule lives in the macro `dbt/macros/is_completed_listen.sql`, called by the fact, so the fixed-row test can exercise it.)
- [X] T027 [US3] Run `make dbt-build DBT_ARGS="--select fct_listens"`. Expected red: `not_null_fct_listens_is_completed_listen` and the completion unit test fail; everything else, including the time zone unit test, passes. Show the result to the owner
- [X] T028 [US3] ✍️ OWNER: write the completion rule on the marked line of `dbt/models/marts/fct_listens.sql`. Assistant: stop here. Tell the owner the line's location, that the rule is the owner's decision of 2026-11-26, `reason_end = 'trackdone'` and `ms_played > 30000` (exclusive), that a null `reason_end` must give false and never null (the `not_null` test and the unit test check it), and that changing the rule requires updating the unit test in T025 and ADR 0003. Write it only if the owner explicitly asks (The owner writes the body of the macro `dbt/macros/is_completed_listen.sql(reason_end, ms_played)`, not a line in the model.)
- [X] T029 [US3] After T028: run `make dbt-build` (whole project); expect all models, tests and unit tests green. Report counts (no rows): fact count equals intermediate count; counts per `content_type`; completed share
- [X] T030 [US3] ✍️ OWNER (learning, checkpoint SC-003): hand calculation. The owner picks the records (about 10 from the sample, around midnight and the daylight-saving dates; on request the assistant lists candidate rows, only `start_ts`, `end_ts`, `ms_played`; synthetic data, safe to show). The assistant gives the owner this query for the chosen ids: `select round(sum(ms_played) / 3600000.0, 4) from marts.fct_listens where (hour_of_day >= 22 or hour_of_day < 6) and listen_id in (...)`. The owner converts by hand and compares. Assistant does not compute the expected value for them. Record only the equal or different outcome and the two totals in `quickstart.md` (synthetic sample, safe)

**Checkpoint**: the fact is green and matches the hand calculation; Stories 1 to 3 work on their own.

---

## Phase 6: User Story 4 - Rules are tested and the build runs in CI (Priority: P2)

**Goal**: The same full build and the role checks run in the pull-request check on the sample data (FR-011 to FR-013).

**Independent Test**: `make pr-check` is green locally on the throwaway database; a deliberately broken rule turns it red with the test named; the owner's database is untouched.

### Tests for User Story 4 (write first)

- [X] T031 [P] [US4] Create `tests/test_dbt_project_db.py` (pytest, English, same style and database fixtures as `tests/test_roles_db.py`): (1) no column named `ip_addr` in any schema except `raw` and the staging model `stg_spotify__streams`, which keeps it by design (query `information_schema.columns`; SC-004, FR-005); (2) as role `agent`, `select count(*) from marts.fct_listens` works and the count is greater than 0 (SC-007); (3) as `agent`, selecting from `staging.int_streams_deduplicated`, `staging.stg_spotify__streams` and `raw.spotify_streams` fails with `permission denied` (FR-013); (4) `dbt` cannot `drop` or `delete` from `raw.spotify_streams` (existing Phase 2 rule still holds). The test skips with a clear message if `marts.fct_listens` does not exist (run `make dbt-build` first); it never prints a value

### Implementation for User Story 4

- [X] T032 [US4] Run `uv run pytest tests/test_dbt_project_db.py -rs` against the local database after T029; expect all pass and no skip
- [X] T033 [US4] In `Makefile` target `pr-check`, run `$(MAKE) dbt-build ENV_FILE=.env.ci` after `$(MAKE) up raw-table roles load SOURCE=sample_data ENV_FILE=.env.ci` and before `test-ci`, inside the existing `set -euo pipefail` block so a dbt failure stops the check and the cleanup trap still removes the throwaway database and `.env.ci`. Do not edit `.github/workflows/ci.yml` (plan: libpq is handled by `libpq-check`)
- [X] T034 [P] [US4] In `.pre-commit-config.yaml`, extend the yamllint `files` regex to also match `^dbt/.*\.ya?ml$` (research R10). Run `make lint`; fix only YAML style findings in the new files (line length 120)
- [X] T035 [US4] Run `make pr-check` locally with `time` (needs Docker); record the elapsed time in `quickstart.md`: it must be under 3 minutes (SC-006), otherwise name the slowest step. Expect green, with the `dbt build` summary visible, no skipped test, and the owner's database unchanged (`select count(*) from raw.spotify_streams` still 2000 afterwards, and no new schema)
- [X] T036 [US4] Prove the check is red when a rule breaks (SC-005): temporarily change the threshold in `dbt/macros/is_completed_listen.sql` to 30001 and run `make dbt-build`; the unit test `fct_listens_completion_and_content_type` must fail and name the expected and actual values; restore the line. Repeat with `local_timezone` set to `UTC` in `dbt/dbt_project.yml` and see `fct_listens_local_time_lisbon` fail; restore. Confirm `git diff` shows no leftover change in those two files
- [ ] T037 [US4] Ask the owner before any remote step. If they agree, push the branch, open the PR and confirm status `checks` is green on GitHub and note its duration, under 3 minutes (SC-006; research R9, contracts/build-and-ci.md); for the red proof on CI, only with the owner's explicit yes, repeat as in Phase 2b with a temporary PR that is closed afterwards

**Checkpoint**: all four stories work; CI covers the build.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T038 [P] Create `docs/adr/0003-listen-business-rules.md` (constitution: ADR for incognito policy and completed-listen threshold): decisions and reasons for the completion rule (`reason_end = 'trackdone'` and `ms_played > 30000`, written by the owner in T028, which also changes the definition of `completed_listens` in `.claude/plans/business-rules.md`), exclusion of private sessions, local date and hour from the start instant, `Europe/Lisbon`, three content types, the dedup identity the owner chose in T019, alternatives considered, review trigger. Format as ADRs 0001 and 0002
- [X] T040 [P] Update `docs/adr/0001-dbt-v2-experimental-postgres.md` "Review trigger" paragraph with the Phase 3 outcome from research R1 (what worked, what needed a fallback), keeping the exit path text
- [X] T041 [P] Rewrite `dbt/README.md`: layers and models, how to run (`make dbt-build`, `DBT_ARGS` for a selection), where the two ✍️ rules live, how the schema macro works, that `target/` and `logs/` are ignored, the privacy warning about `dbt show` on real data
- [X] T042 [P] Update `README.md` (commands table: `libpq-check`, `dbt-build`; the libpq5 note now says make installs it and asks for sudo) and `docs/reference/architecture.md` (layers section: the intermediate layer lives in the `staging` schema, why)
- [X] T043 [P] Update `.claude/plans/implementation-plan.md` Phase 3: replace the bullets' future tense by a "Done <date>" checkpoint line with the figures from T014, T020, T029 and T030 (counts only), and mark the two open decisions in `.claude/plans/business-rules.md` ("Completed listen threshold", "Do podcasts count", "Private sessions", "Audiobooks") as resolved with the chosen value
- [ ] T044 Ask the owner whether to run the checkpoint on the real export (SC-001, second clause) and record the answer in `quickstart.md` (run, or deferred with the reason); they chose the sample database for now. If yes, `make load SOURCE=data` replaces the table content, then `make dbt-build`; report only counts (7,922 staging rows, rows removed as duplicates, private sessions 0, `content_type` counts, audiobook 0); never `dbt show`. Then, with the owner's agreement, reload the sample (`make load SOURCE=sample_data`) so the local database returns to its documented state
- [ ] T045 Final pass: `make lint`, `make pr-check`, `uv run pytest -rs` all green with no skip; `git status` shows only intended files (no `dbt/target`, no `dbt/logs`, no `.env`); `gitleaks git` over the new commits (when the owner commits) reports nothing; update the memory note about the project status

---

## Dependencies & Execution Order

- **Phase 1** (T001 to T008, and T039) first. T006 (sudo) blocks T007 and every database task; T007 showed that unit tests need `format: sql` (research R1). T001 to T005 are independent of each other except T001 needs nothing else.
- T039 (constitution amendment) sits at the end of Phase 1 and must be done before T021 and T026; its ID is kept out of file order on purpose so no cross-reference changes.
- **Phase 2** (T009) needs Phase 1. It blocks all stories.
- **US1** (T010 to T014) needs Phase 2. **US2** (T015 to T020) needs US1's model. **US3** (T021 to T030) needs US2's model and the owner's T019. **US4** (T031 to T037) needs US3 built.
- The two ✍️ steps (T019, T028) are hard stops: the stories before them are demonstrably red or inert, which is the planned exercise.
- **Polish** (T038 and T040 to T045): T038 needs T019 and T028 decided; T043 and T044 need the figures from earlier phases.

### Parallel opportunities

- Phase 1: T002, T003, T004, T005 together.
- US1 tests: T010, T011, T012 together; US2 tests: T015, T016, T017; US3 tests: T021, T022, T023; then T024 and T025 (same file, in order).
- Polish: T038 and T040 to T043 mostly in parallel (different files).

```text
Example, Phase 1 parallel batch:
Task: "T002 .gitignore entries"
Task: "T003 dbt/dbt_project.yml"
Task: "T004 dbt/profiles.yml"
Task: "T005 dbt/macros/generate_schema_name.sql"
```

## Implementation Strategy

- **MVP**: Phase 1, Phase 2 and User Story 1 (T001 to T014): a typed staging layer built by `dbt build` as the `dbt` role. This proves the experimental adapter, the schema macro and the grants before any rule is written.
- **Incremental**: add US2 (privacy door), then US3 (the product), each green before the next. US4 closes the loop in CI.
- **Learning order**: the red tests at T018 and T027 come first on purpose; the owner's rules (T019, T028) turn them green. Do not skip ahead and fill the placeholders.
- **Stop conditions**: if T007 shows the adapter cannot do (b) or (c), stop and discuss the ADR 0001 exit path with the owner before writing more models.

## Notes

- Each task names its file or command; tasks marked ✍️ OWNER end with the assistant stopping.
- Commit only when the owner asks; one logical commit per phase is a good grouping.
- Every figure written to a file comes from the synthetic sample or is a count; no value from `data/` is stored.
