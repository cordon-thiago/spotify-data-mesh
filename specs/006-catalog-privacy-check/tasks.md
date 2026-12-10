---
description: "Task list for Listened Catalog and Privacy Check (Phase 4)"
---

# Tasks: Listened Catalog and Privacy Check

**Input**: Design documents from `/specs/006-catalog-privacy-check/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md). Phases 0 to 3 merged; `uv sync` done; branch `006-catalog-privacy-check`.

**Tests**: Included. The spec requires them (FR-010 to FR-018). Tests are written before the thing they check and stay red until it exists.

**Organization**: Tasks are grouped by user story. Paths are relative to the repository root `/home/thiago/GitHub/spotify-data-mesh`. Do not commit, push or open a pull request unless the owner asks.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1 to US3 from spec.md
- Language rule (constitution): all code, comments, config, YAML and docs in English.
- Privacy rule (constitution I and V, spec FR-014): never print, log or commit a value from `data/`. Against the real export run only counts. Never stage `.env`. Failure messages of the new check hold names, never values.
- Database rule: the local database holds the 2,000-row sample. Never run `make raw-table` on it casually (it drops the table).
- Docker: if `docker version` fails in WSL, tasks that need the database stop and ask the owner to enable WSL integration. Other tasks continue.
- No ✍️ owner exercise in this phase.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Baseline, constitution amendment, contract-field probe, lint target

- [X] T001 Verify the baseline without changing it: container healthy, `select count(*) from raw.spotify_streams` as owner is 2000 (the sample), `make dbt-build` is green (3 models, tests pass), and note how long `make pr-check` takes today in `specs/006-catalog-privacy-check/research.md` under a new heading "Baseline" (SC-007). If the table is missing or empty, ask the owner before running `make raw-table roles load SOURCE=sample_data`
- [X] T002 [P] Amend `.specify/memory/constitution.md` to 1.0.4 (PATCH): in Principle II the product list `spotify_streams`, `listens`, `listened_catalog` becomes `spotify_streams`, `listens`, `listened_tracks`, `listened_episodes`, `listened_audiobooks`; update the version line, the "Last Amended" date, and replace the Sync Impact Report comment at the top with one for 1.0.3 to 1.0.4 (reason: clarified spec 2026-12-01 splits the catalog into three products)
- [X] T003 [P] Probe the contract linter (research R6) on a scratch copy in the scratchpad directory, not in `contracts/`: copy `contracts/spotify_streams.odcs.yaml`, add `customProperties: [{property: upstream, value: spotify-streams}]` at the top level, run `uv run datacontract lint <copy>`. Write the result (pass or fail, no data) under R6 in `research.md`. If it fails, record that lineage goes only in `description.usage` and tell T013 to T016 to skip `customProperties`
- [X] T004 [P] In `Makefile`, change target `lint-contract` to lint every contract: `for f in contracts/*.odcs.yaml; do uv run datacontract lint "$$f" || exit 1; done`; update its help text to "Validate every data contract with the Data Contract CLI". Confirm `make lint-contract` still passes with the one existing contract

**Checkpoint**: baseline recorded; `make lint-contract` green; R6 decided.

---

## Phase 2: Foundational (Blocking Prerequisites)

None. Every story builds on `fct_listens`, the roles and the contract format that already exist. The ordering between stories is in "Dependencies" below.

---

## Phase 3: User Story 2 - Listened catalog, one dimension per content type (Priority: P1)

**Goal**: three dimension marts, one row per distinct item of each content type, agreeing with `fct_listens`.

**Independent Test**: `make dbt-build` on the sample database is green; per dimension the row count equals the distinct key count of its type in `fct_listens`; the fact-match test and the unit tests pass.

### Tests for User Story 2 (write first, red until the models exist)

- [X] T005 [P] [US2] Create `dbt/tests/assert_dimension_facts_match_fact.sql` (singular test, no row = pass, comment at the top saying what it protects, SC-001 and SC-002): for each of the three dimensions, a full outer join on the key between the dimension and an aggregate of `ref('fct_listens')` (`count(*)` as `listens`, `sum(ms_played) / 3600000.0` as `hours_listened`, grouped by the key, filtered on `content_type` = `music` for tracks, `podcast` for episodes, `audiobook` for audiobooks and on the key not null) and return a row when a key exists on one side only or when `listens` or `hours_listened` differ. The three checks are `union all`ed and carry a column naming the dimension
- [X] T006 [P] [US2] In `dbt/models/marts/_marts__unit_tests.yml`, append three unit tests, one per dimension, in `format: sql` and listing every output column in the expectation, as the existing unit tests do (their header comment explains why). Each gives rows of `ref('fct_listens')` with all its columns: (a) `dim_listened_tracks_latest_values`: two listens of one `spotify_track_uri` with different `track_name`, `artist_name` and `album_name` and different `start_ts`, expect one row with the values of the later listen, `listens` 2, the right `hours_listened`, `first_listened_at` of the earlier and `last_listened_at` of the later; and two listens of two different URIs with the same name, expect two rows; (b) `dim_listened_episodes_latest_values` and (c) `dim_listened_audiobooks_latest_values`: the same latest-listen case, with `episode_name` and `episode_show_name`, and `audiobook_title`, and two chapters of one audiobook counting as one row with `listens` 2. Equal `start_ts` between two listens of one key is covered by a row pair in (a) that breaks the tie with `listen_id`

### Implementation for User Story 2

- [X] T007 [P] [US2] Create `dbt/models/marts/dim_listened_tracks.sql` per [data-model.md](data-model.md): from `ref('fct_listens')` where `spotify_track_uri` is not null, one row per `spotify_track_uri` with `track_name`, `artist_name`, `album_name` taken from the listen with the largest `start_ts` (ties by largest `listen_id`, `row_number()` over the partition), plus `min(start_ts) as first_listened_at`, `max(start_ts) as last_listened_at`, `count(*) as listens`, `sum(ms_played) / 3600000.0 as hours_listened`. Header comment: grain, key, built from the fact only, latest-listen rule (research R2)
- [X] T008 [P] [US2] Create `dbt/models/marts/dim_listened_episodes.sql`: same pattern, key `spotify_episode_uri`, descriptive columns `episode_name` and `episode_show_name`, filter on the key not null. No artist column
- [X] T009 [P] [US2] Create `dbt/models/marts/dim_listened_audiobooks.sql`: same pattern, key `audiobook_uri`, descriptive column `audiobook_title`, filter on the key not null. Chapters are not a dimension; chapter listens count for the audiobook
- [X] T010 [US2] In `dbt/models/marts/_marts__models.yml`, add the three models with a description each (grain, key, rule for descriptive values, "built from fct_listens") and column descriptions as in data-model.md. Tests: `unique` and `not_null` on the key only (the other columns cannot be null by construction, data-model.md). Quote the constraints from data-model.md: descriptive columns "Nullable"; `listens` bigint; `hours_listened` numeric; `first_listened_at` and `last_listened_at` timestamptz
- [X] T011 [US2] Run `make dbt-build` on the sample database. Expected: 6 models, all tests and the three new unit tests pass. Record in `research.md`, under a heading "Sample counts", the row count of each dimension and the distinct key counts from `fct_listens` (counts only, they must be equal), and that `assert_dimension_facts_match_fact` is green. If a unit test fails because of the adapter, apply the fallback used in Phase 3 (research R1 of spec 005) and note it

**Checkpoint**: three dimensions built and tested on the sample.

---

## Phase 4: User Story 3 - Contracts for the curated data products (Priority: P1)

**Goal**: four new ODCS contracts, each property described and classified, linted and matching its table.

**Independent Test**: `make lint-contract` is clean on five contracts and `uv run pytest tests/test_mart_contracts.py` passes; removing one property from a contract makes it fail.

### Tests for User Story 3

- [X] T012 [P] [US3] Create `tests/test_mart_contracts.py` (same style and skip behavior as `tests/test_contract.py`: reuse `read_settings` and `connect` from `test_roles_db`; skip with a reason when the database or `marts.fct_listens` is missing; print only names). Parametrize over `contracts/listens.odcs.yaml`, `listened_tracks`, `listened_episodes`, `listened_audiobooks`. Rules: (1) every property has a non-empty description; (2) every property has exactly one classification in {restricted, confidential, internal}; (3) no property is `restricted`, and the name `ip_addr` is absent; (4) in `listens` only `conn_country` is confidential and all others internal, and the dimension contracts have only internal properties; (5) each contract has `schema[0].physicalName` of the form `marts.<table>` and names its upstream (the id `spotify-streams` for `listens`, `listens` for the dimensions) in `description.usage` text; (6) rules written in the contract: `listens` text mentions `Europe/Lisbon`, private sessions, `trackdone` and `30000`; each dimension text mentions the most recent listen; (7) against the live table, by `information_schema.columns` (`ordinal_position`, `data_type`): every contract property exists in the table, in the same relative order, with `physicalType` equal to `data_type`, and the failure lists names only. A table column missing from the contract is NOT checked here (privacy check rule P2). No lint test (research R7)

### Implementation for User Story 3

- [X] T013 [P] [US3] Create `contracts/listens.odcs.yaml` in the shape of `contracts/spotify_streams.odcs.yaml`: `id: listens`, `name: listens`, `domain: listening`, `version: 1.0.0`, `status: active`, description (purpose, limitations, usage naming `spotify-streams` as upstream and `listened_tracks`, `listened_episodes`, `listened_audiobooks` as consumers), roles (`dbt` write, `agent` read), `schema[0]` with `name` and `physicalName: marts.fct_listens`, `physicalType: table`, and one property per column of `marts.fct_listens`, in table order. Read the column names, order and types from the built table as owner with a catalog query on `information_schema.columns` (names and types only), never guess `physicalType`. `conn_country` is `confidential`, all others `internal`, no `ip_addr`. Descriptions copy the rules from `dbt/models/marts/_marts__models.yml` and ADR 0003: private sessions excluded and why, duplicates removed, completed listen is `reason_end = 'trackdone'` and `ms_played` greater than 30000, content type from the filled fields, local date and hour from the start instant in `Europe/Lisbon`, nullable booleans mean unknown when null. Add `customProperties` upstream only if T003 passed
- [X] T014 [P] [US3] Create `contracts/listened_tracks.odcs.yaml`: `physicalName: marts.dim_listened_tracks`, one property per column in table order (types read from the built table), all `internal`, upstream `listens`, the latest-listen rule for `track_name`, `artist_name`, `album_name` in the description, `listens` counts every listen whether completed or not, `artist_name` only exists for music
- [X] T015 [P] [US3] Create `contracts/listened_episodes.odcs.yaml`: `physicalName: marts.dim_listened_episodes`, same pattern, show instead of artist
- [X] T016 [P] [US3] Create `contracts/listened_audiobooks.odcs.yaml`: `physicalName: marts.dim_listened_audiobooks`, same pattern, chapters roll up to the audiobook
- [X] T017 [US3] Run `make lint-contract` (five contracts clean) and `uv run pytest tests/test_mart_contracts.py -v` on the sample database (needs T011). Fix the contracts, not the tests, until green. Then prove it is not vacuous: in a scratch copy of one contract (scratchpad, not `contracts/`) remove one property and confirm rule 7 would fail, by running the comparison against the copy; discard the copy

**Checkpoint**: five contracts lint clean and match the tables.

---

## Phase 5: User Story 1 - Privacy check (Priority: P1)

**Goal**: one test that fails when a restricted name reaches any schema past the staging source, or when a mart column or table is missing from the contracts, with a repeatable red proof.

**Independent Test**: `uv run pytest tests/test_privacy_marts.py -v` passes on the real marts; the rolled-back probe with `ip_addr` makes the check fail naming `marts.zz_privacy_probe.ip_addr`.

### Tests and implementation for User Story 1

- [X] T018 [US1] Create `tests/test_privacy_marts.py` per [contracts/privacy-check.md](contracts/privacy-check.md). (a) A pure function `find_violations(restricted_names, mart_contracts, columns)` (restricted names: set of strings from all contracts; mart contracts: `{table: set of property names}`; columns: list of `(schema, table, column)`) returning a sorted list of message strings with names only, implementing P1 (name restricted, every schema except `raw` and `(staging, stg_spotify__streams)`), P2 (mart column not in its contract), P3 (mart table with no contract). (b) A loader that reads every `contracts/*.odcs.yaml` with PyYAML: restricted names from properties with `classification: restricted`; mart contracts from `schema[].physicalName` starting with `marts.`. (c) Pure tests with synthetic data, no database: pass case; P1 with a restricted name in a mart whose contract lists it as `internal`; P1 in the intermediate layer (`staging.int_streams_deduplicated`); the allowed `stg_spotify__streams` case; P2; P3; and that messages contain no value. (d) Database tests reusing `read_settings` and `connect` from `test_roles_db`, as `owner`, skipping with a reason when the database or `marts.fct_listens` is missing: baseline (catalog columns of every schema except `raw`, `pg_catalog`, `information_schema` through `information_schema.columns`, then `find_violations` returns an empty list), and the red proof: in one transaction on one connection `create table marts.zz_privacy_probe (ip_addr inet)`, run the same catalog read and function, assert the messages name `marts.zz_privacy_probe.ip_addr` (P1) and `marts.zz_privacy_probe` (P3), then `rollback` in a `finally`. Never select a row of any table. Needs T013 to T016 for the baseline to pass
- [X] T019 [US1] In `tests/test_dbt_project_db.py`, delete `test_no_ip_addr_column_past_staging` and its section comment, and update the module docstring (the first lines say it covers privacy: say the column check now lives in `tests/test_privacy_marts.py`). Keep every other test. Run `uv run pytest tests/test_dbt_project_db.py -q` to confirm the rest still passes
- [X] T020 [US1] Run `uv run pytest tests/test_privacy_marts.py -v` on the sample database: all pass, no skip. Confirm after the run that `marts.zz_privacy_probe` does not exist (`select to_regclass('marts.zz_privacy_probe')` is null) and that no mart changed
- [X] T021 [US1] Manual red proof (checkpoint, show it to the owner step by step, sample database only; quickstart step 4): (1) in `dbt/models/marts/fct_listens.sql` add `null::inet as ip_addr` to the select, a scratch change; (2) `make dbt-build DBT_ARGS="--select fct_listens"` (the dimension models may fail or not, only the fact matters here); (3) `uv run pytest tests/test_privacy_marts.py -v` and show it failing with `marts.fct_listens.ip_addr` and the rule, no value; (4) `git checkout dbt/models/marts/fct_listens.sql`, rebuild with `make dbt-build`, run again: pass. End with `git status` showing no change to `dbt/models/`. Note the four outcomes (names only) in `research.md` under "Red proof"
- [X] T022 [US1] Owner-gated, optional: the CI red proof (SC-006) needs a temporary pull request, which publishes a branch. Do NOT do it unless the owner asks. If asked: from a scratch branch add the scratch column of T021, push, open a draft PR, confirm the `checks` status is red with the privacy test named, close the PR without merging and delete the branch, then record the result in `research.md`

**Checkpoint**: check green on real marts, red on the probe and on the scratch change.

---

## Phase 6: Polish and Cross-Cutting Concerns

- [X] T023 [P] Update `contracts/README.md`: five products (`spotify_streams`, `listens`, `listened_tracks`, `listened_episodes`, `listened_audiobooks`), the privacy check and the contract-versus-table test, `make lint-contract` lints all, remove "come in Phase 4"
- [X] T024 [P] Update `docs/reference/architecture.md`: the marts row and diagrams (`dim_listened_catalog` becomes three dimensions, keys and relationships to `fct_listens`), the data products list and flow (three curated products, `listens`, status Implemented Phase 4), the Privacy CI row (Implemented, Phase 4, name the test file), the contracts row (five contracts), the folder tree and spec folders (add 006), and the "Partly implemented" wording
- [X] T025 [P] Update `.claude/plans/implementation-plan.md`: the file tree (three dimensions and four contracts instead of `dim_listened_catalog` and `listened_catalog`), and the Phase 4 section text with the real names and the four-part scope; leave the checkpoint line for T029
- [X] T026 [P] Update `README.md`: status line to Phase 4 done and next Phase 5; the `make lint-contract` row ("every contract"); the test list or quality-gate section if it names the IP test
- [X] T027 Run `make pr-check` (the throwaway database, never the owner's). Expected: green, no skipped test, total time under 60 s (SC-007; compare with the baseline in T001). Confirm the owner database is untouched: raw row count equals the T001 value. Also confirm FR-020: `git diff origin/main -- sql/roles.sql` is empty, and the privilege tests of `tests/test_roles_db.py` (default privileges on `marts` for `agent`) passed in the same run
- [X] T028 Owner-gated: real export counts (quickstart step 6). Ask the owner before running `make dbt-build` on the database that holds the real export. If approved, record only counts (rows per dimension, sum of listens per type equals the typed listens of `fct_listens`) under "Real export" in `research.md`. No name, URI or other value is printed or written. If the owner declines, mark the task "skipped by owner" and say so in T029
- [X] T029 Final pass: walk the spec FR-001 to FR-020 and SC-001 to SC-008 and tick each in a short table at the end of `specs/006-catalog-privacy-check/research.md` with the test or file that proves it (name "Requirement coverage"); confirm every item of `checklists/requirements.md` is still checked; run `gitleaks git --redact --no-banner --log-opts="origin/main..HEAD"` through `make scan`; `git status` shows no `data/` file, no `.env`. Then write the Phase 4 checkpoint line in `.claude/plans/implementation-plan.md` ("Done 2026-MM-DD (spec in `specs/006-catalog-privacy-check/`)" with counts, red proof outcome and `make pr-check` time, no values). Do not commit unless the owner asks

---

## Dependencies and Execution Order

### Phase dependencies

- Setup (Phase 1): no dependencies. T002, T003, T004 run in parallel after T001 or alongside it.
- Foundational (Phase 2): none.
- US2 (Phase 3) needs Phase 1. Tests T005 and T006 first, then models T007 to T009, then T010 and T011.
- US3 (Phase 4) needs US2 built (T011), because contracts take their columns and types from the built tables and `listens` needs the fact only. T012 can be written while US2 runs; T013 can start right after T001 (the fact exists), T014 to T016 after T011.
- US1 (Phase 5): the pure tests of T018 need nothing; its baseline database test needs all four contracts (T013 to T016). T019 is independent of T018 but is done in the same change so no test checks the same thing twice. T021 needs T020.
- Polish (Phase 6): after US1 to US3. T027 needs everything; T029 is last.

The stories are labeled by priority (all P1) but the build order is US2, US3, US1 because each consumes the previous one: dimensions, then contracts that describe them, then the check that compares contracts with tables.

### Parallel opportunities

- T002, T003, T004 (different files).
- T005 and T006 (different files); T007, T008, T009 (different files).
- T012 with T013; T014, T015, T016.
- T023 to T026.

### Parallel example: User Story 2

```text
T005 dbt/tests/assert_dimension_facts_match_fact.sql
T006 dbt/models/marts/_marts__unit_tests.yml
then T007 dbt/models/marts/dim_listened_tracks.sql
     T008 dbt/models/marts/dim_listened_episodes.sql
     T009 dbt/models/marts/dim_listened_audiobooks.sql
```

## Implementation Strategy

MVP is US2 then US3 then US1 in order, because the privacy check only has something to prove once the products and contracts exist. A useful stopping point after Phase 4 is the dimensions plus contracts, with the privacy check as the final increment. Each phase ends at a checkpoint that runs on the sample database; the real export is touched only by T028, with the owner's consent and counts only.

## Notes

- Do not weaken a test to make it pass; fix the model or contract.
- If the adapter cannot run a unit test, use the Phase 3 fallback and record it.
- Commit only when the owner asks, one commit per logical step (suggested: setup, dimensions, contracts, privacy check, docs).
