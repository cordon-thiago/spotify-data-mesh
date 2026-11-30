# Implementation Plan: Staging and Listens Fact

**Branch**: `005-dbt-staging-fct-listens` | **Date**: 2026-11-22 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/005-dbt-staging-fct-listens/spec.md`

## Summary

Phase 3 creates the first real dbt project, in `dbt/`, with three layers over `raw.spotify_streams`: `stg_spotify__streams` (typed, renamed, start instant derived, nothing removed), `int_streams_deduplicated` (no `ip_addr`, duplicates removed, private sessions excluded; the only door from the restricted source to the marts) and `fct_listens` (one row per listen, local date, hour and day of week in `Europe/Lisbon` taken from the **start** instant, `content_type` from the filled descriptor fields, `is_completed_listen`). Rules are tested with generic tests (unique, not null, accepted values), six singular tests, two unit tests (time zone conversion; completion threshold and content type) and one pytest module that checks the result through the database roles (no IP column outside `raw`, the `agent` role reads `marts` and nothing else). A `make dbt-build` target runs the build (after `make libpq-check`, which installs the system library `libpq5` when it is missing); `make pr-check` runs it on the throwaway database before the pytest suite, so CI covers it with no change to the workflow's single definition. The two ✍️ rules, the dedup identity and the 30 s threshold, are isolated in two marked places that the owner writes; the tests are written first and stay red until the owner fills them in. Choices are in [research.md](research.md).

## Technical Context

**Language/Version**: SQL (PostgreSQL 16 dialect) with Jinja, YAML, Make; Python 3.12 (existing, for pytest)

**Primary Dependencies**: `dbt-oss` 2.0.8 (already pinned, ADR 0001) with the experimental Postgres adapter; system library `libpq5` (not installed on this machine yet, see Constraints). No dbt packages: nothing in this phase needs `dbt_utils`.

**Storage**: PostgreSQL 16. Reads `raw.spotify_streams`; writes views to `staging` (staging and intermediate) and a table to `marts` (`fct_listens`). No new schema, no change to `sql/roles.sql`.

**Testing**: dbt generic, singular and unit tests via `dbt build`; new `tests/test_dbt_project_db.py` (pytest, uses the database roles); existing suite unchanged.

**Target Platform**: Linux / WSL2 locally; `ubuntu-latest` runner in CI.

**Project Type**: Data transformation project (dbt) inside the existing repository.

**Performance Goals**: `dbt build` under 60 s on the real export (7,922 rows) and under 30 s on the sample; the PR check stays under 3 minutes (SC-006).

**Constraints**: `libpq5` is missing on this machine; `make libpq-check` (a prerequisite of `make dbt-build`) installs it with `sudo apt-get` when absent, so the owner types the sudo password once and the CI runner needs nothing extra; the experimental adapter may lack a feature (unit tests, time zone functions), so the first task of implementation is a probe with a fallback for each (research R1). The build runs as the `dbt` role with the Phase 2 grants and no manual grant (FR-013). No real value in any committed file, fixture, log or output (FR-014); `dbt/logs/` and `dbt/target/` are git-ignored. The ✍️ rules are written by the owner (FR-015).

**Scale/Scope**: 3 models, 1 source, ~14 columns exposed in the fact, ~25 tests (6 singular, 2 unit, the rest generic in YAML), 7,922 real rows and 2,000 sample rows.

**Open items resolved in research.md**: where the intermediate layer lives without a new schema, how the profile reads credentials, the identity key shape, how content type and day of week are defined, how to unit-test the conversion, how `pr-check` runs dbt, how to keep the ✍️ parts red-first without blocking the rest.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
| --- | --- | --- |
| I. Privacy by Permission | PASS | `int_streams_deduplicated` drops `ip_addr`; `fct_listens` selects only from it, never from staging or raw. `agent` keeps no grant on `staging`, so intermediate views placed there stay unreadable; marts default privileges give `agent` read on the fact. A pytest module proves both through the roles (SC-004, SC-007). |
| II. Contracts as Code | PASS (deferred part noted) | The `listens` contract and the restricted-field-in-marts test are Phase 4. Business rules (threshold, incognito, content types, time zone) are written in model YAML descriptions now and an ADR; the contract copies them in Phase 4. |
| III. Layered, Tested Transformations | PASS | `staging` → `intermediate` → `marts`, names `stg_spotify__streams`, `int_streams_deduplicated`, `fct_listens`, one `_<folder>__models.yml` per folder, staging and intermediate as views, marts as table. Start derived as `ts - ms_played`; nullable booleans stay nullable; two unit tests (completion and content type; local time in Lisbon) and singular tests for the other logic rules. |
| IV. Frozen, Reproducible Eval | PASS (not applicable) | |
| V. Reproducible Without Personal Data | PASS | Builds and tests run on `sample_data/`, which already holds duplicates, private sessions, audiobooks and daylight-saving cases. Logs and `target/` are ignored. The real export is used only for counts. |
| VI. Learning-First Phased Delivery | PASS | One concept (dbt layers, tests, business rules), one running deliverable, one checkpoint. The dedup rule and the completion rule (`trackdone` and more than 30 s) are ✍️: tasks prepare tests and the marked places, the owner writes the rules. |
| Technology constraints | DEVIATION, resolved by amendment | The constitution's naming line says `content_type` is `music`/`podcast`; the clarified spec adds `audiobook`. A PATCH amendment (1.0.3) is a task of this phase, with a Sync Impact Report. |
| Quality gates | PASS | "Done only when `dbt build` passes" becomes mechanical in `make pr-check`. The constitution asks for an ADR on the incognito policy and the completed-listen threshold: ADR 0003, written after the owner chooses the rules. |

**Post-design re-check**: unchanged. The only deviation is the naming line, handled by the amendment task. Complexity Tracking below is empty.

## Project Structure

### Documentation (this feature)

```text
specs/005-dbt-staging-fct-listens/
├── plan.md              # This file
├── research.md          # Decisions, alternatives, risks (R1 to R12)
├── data-model.md        # Layers, columns, rules, tests per model
├── quickstart.md        # Prerequisites, build, checkpoint with hand calculation
├── contracts/
│   ├── models.md        # Columns and guarantees of each model (the fact is what Phase 4 contracts)
│   └── build-and-ci.md  # make targets, profile, pr-check order, what runs where
├── checklists/requirements.md
└── tasks.md             # created by /speckit-tasks
```

### Source Code (repository root)

```text
dbt/
├── dbt_project.yml                  # project, materializations per folder, vars (time zone, bounds)
├── profiles.yml                     # reads POSTGRES_* and DBT_PASSWORD from the environment; no secret
├── README.md                        # updated: layout, commands, the two ✍️ places
├── macros/
│   └── generate_schema_name.sql     # use the configured schema name as is (no target prefix)
├── models/
│   ├── staging/
│   │   ├── _spotify__sources.yml    # source raw.spotify_streams (+ freshness-free, tests on source)
│   │   ├── _staging__models.yml
│   │   └── stg_spotify__streams.sql
│   ├── intermediate/
│   │   ├── _intermediate__models.yml
│   │   └── int_streams_deduplicated.sql   # ✍️ dedup rule
│   └── marts/
│       ├── _marts__models.yml
│       ├── _marts__unit_tests.yml   # unit tests: time zone conversion, completion and content type
│       └── fct_listens.sql          # calls the macro is_completed_listen (✍️ owner rule, dbt/macros/)
└── tests/
    ├── assert_null_booleans_preserved.sql
    ├── assert_content_type_matches_fields.sql
    ├── assert_ts_in_plausible_range.sql
    ├── assert_no_private_sessions.sql
    ├── assert_no_exact_duplicates.sql
    └── assert_hour_and_weekday_in_range.sql
Makefile                             # + libpq-check and dbt-build targets; pr-check runs dbt-build before test-ci
.gitignore                           # + dbt/target/
.pre-commit-config.yaml              # yamllint also covers dbt/**/*.yml
                                     # .github/workflows/ci.yml unchanged: libpq5 is handled by make libpq-check
tests/
└── test_dbt_project_db.py           # SC-004 and SC-007 through the database roles
docs/
├── adr/0003-listen-business-rules.md  # threshold, incognito, content types, start-instant rule
└── reference/architecture.md          # layers section updated
README.md                              # dbt commands; libpq5 note says make installs it
.specify/memory/constitution.md        # PATCH 1.0.3: content_type values
```

**Structure Decision**: One dbt project in the existing `dbt/` folder, as the repository conventions already define. The intermediate layer reuses the `staging` schema so no role or grant changes (research R2). The workflow stays a thin caller of `make pr-check`.

## Complexity Tracking

| Deviation | Why | Simpler alternative rejected |
| --- | --- | --- |
| Principle II ("business rules MUST be written in the contract") is met in Phase 4, not here | The `listens` contract and its restricted-field test are planned for Phase 4 (implementation plan). A contract written now would be rewritten once the owner chooses the ✍️ rules (T019, T028). | Writing the contract now: rejected. Interim: rules live in model YAML descriptions and ADR 0003, which Phase 4 copies into the contract. |
| Naming amendment: `content_type` gains `audiobook` | Clarified spec (2026-11-22). Handled by T039 before any model uses the value. | Keeping two values: rejected, it would hide audiobook rows. |
