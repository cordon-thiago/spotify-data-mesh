# Implementation Plan: Listened Catalog and Privacy Check

**Branch**: `006-catalog-privacy-check` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/006-catalog-privacy-check/spec.md`

## Summary

Phase 4 adds three dimension marts built on top of `fct_listens`, one per content type: `dim_listened_tracks` (key `spotify_track_uri`), `dim_listened_episodes` (key `spotify_episode_uri`) and `dim_listened_audiobooks` (key `audiobook_uri`). Each row carries the descriptive attributes of its type, taken from the most recent listen, and four listening facts: `first_listened_at`, `last_listened_at`, `listens`, `hours_listened`. Building on `fct_listens` (not on the intermediate layer) makes the dimensions agree with the fact by construction and keeps the only door from the restricted source untouched. Four ODCS contracts are added (`listens`, `listened_tracks`, `listened_episodes`, `listened_audiobooks`), in the format of `spotify_streams`, each property classified. One new pytest module reads the classifications from every contract and the real column list from the database catalog, and fails when a column anywhere past the staging source carries a restricted name, or when a mart column is missing from its contract or a mart has no contract; it replaces the hard-coded `ip_addr` test of Phase 3; a rolled-back probe table with an `ip_addr` column gives the repeatable red proof with no change to any mart. A second module generalizes the description, classification and contract-to-table comparison (name, order, type) to the four new contracts; the lint is not repeated there because the commit hooks and `make pr-check` already lint every contract. dbt gets generic tests on the keys, one singular test and one unit test per dimension. `make pr-check` and CI already run `dbt-build` then pytest, so no workflow change is needed. Choices are in [research.md](research.md).

## Technical Context

**Language/Version**: SQL (PostgreSQL 16) with Jinja, YAML, Make; Python 3.12 (existing, pytest, PyYAML, psycopg already dependencies)

**Primary Dependencies**: `dbt-oss` 2.0.8 and the Data Contract CLI, both already pinned. No new dependency, no dbt package.

**Storage**: PostgreSQL 16. Three new tables in `marts` built by the `dbt` role. No new schema, no change to `sql/roles.sql` (default privileges already give `agent` read on new marts).

**Testing**: dbt generic, singular and unit tests via `dbt build`; new `tests/test_mart_contracts.py` and `tests/test_privacy_marts.py` (pytest, real roles, skipped when the database or marts are missing, as the existing database tests do).

**Target Platform**: Linux / WSL2 locally; `ubuntu-latest` runner in CI through `make pr-check`.

**Project Type**: Data transformation project (dbt) plus contract files and tests, inside the existing repository.

**Performance Goals**: privacy check under 30 s on the sample database (SC-004); `make pr-check` under 60 s in total (SC-007; it takes about 20 s today).

**Constraints**: Phase 3 behavior unchanged (`fct_listens` columns and tests stay as they are). Check reads no row values and prints only model and column names (FR-013, FR-014). The red proof must not leave a restricted column in any mart or in git (FR-016): it uses a transaction that is rolled back. The owner's database is never used by `pr-check`. Everything in English.

**Scale/Scope**: 3 models, 4 contracts, 2 pytest modules, 1 singular test, 3 unit tests, about 12 properties per contract at most, 2,000 sample rows (7,922 on the real export, counts only).

**Open items resolved in research.md**: what the dimensions are built from, how the descriptive value is chosen, what the privacy check compares, which database role runs it, how the red proof stays out of git, how lineage is declared in a contract, how the null content type case is reported.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
| --- | --- | --- |
| I. Privacy by Permission | PASS | Dimensions select only from `fct_listens`, itself built from `int_streams_deduplicated`; no new route from `raw` or `staging`. `agent` gets read on the new marts through existing default privileges and nothing else (FR-020, tested). The privacy check is the guard Phase 3 deferred. |
| II. Contracts as Code | PASS | Closes the Phase 3 deferral: the `listens` contract and the dimension contracts carry the business rules, and "a CI test MUST fail if any restricted field appears in a mart" becomes `tests/test_privacy_marts.py`. |
| III. Layered, Tested Transformations | PASS | `dim_` naming, tables in `marts`, one `_marts__models.yml`, schema tests on keys, a singular test and unit tests for the logic (descriptive-value choice). Podcasts and audiobooks never count as artists: the tracks dimension is the only one with an artist column. |
| IV. Frozen, Reproducible Eval | PASS (not applicable) | |
| V. Reproducible Without Personal Data | PASS | Everything runs on `sample_data/`. The real export is used only for counts at the checkpoint. |
| VI. Learning-First Phased Delivery | PASS | One concept (multiple data products, contracts as code, a guard test), one running deliverable, one checkpoint (red proof). No ✍️ exercise in the plan for this phase. |
| Technology constraints | DEVIATION, resolved by amendment | Principle II names the products `spotify_streams`, `listens`, `listened_catalog`. The clarified spec replaces `listened_catalog` by three products. A PATCH amendment (1.0.4) with a Sync Impact Report is a task of this phase. |
| Quality gates | PASS | "Done when `dbt build` passes and contract and privacy tests pass" becomes mechanical in `make pr-check`. |

**Post-design re-check**: unchanged. The only deviation is the product list in Principle II, handled by the amendment task. Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/006-catalog-privacy-check/
├── plan.md              # This file
├── research.md          # Decisions, alternatives, risks (R1 to R9)
├── data-model.md        # Dimension columns, rules, tests; contract layout
├── quickstart.md        # Build, checks, red proof, checkpoint
├── contracts/
│   ├── dimensions.md    # Columns and guarantees of the three dimensions
│   └── privacy-check.md # What the privacy check compares, its failures and its output rules
├── checklists/requirements.md
└── tasks.md             # created by /speckit-tasks
```

### Source Code (repository root)

```text
dbt/models/marts/
├── dim_listened_tracks.sql           # one row per spotify_track_uri, from fct_listens
├── dim_listened_episodes.sql         # one row per spotify_episode_uri
├── dim_listened_audiobooks.sql       # one row per audiobook_uri
├── _marts__models.yml                # + three models: unique and not_null keys, descriptions
└── _marts__unit_tests.yml            # + three unit tests: most recent listen wins for descriptive values
dbt/tests/
└── assert_dimension_facts_match_fact.sql      # per key: listens and hours equal the recomputed values; no key missing or extra
contracts/
├── listens.odcs.yaml
├── listened_tracks.odcs.yaml
├── listened_episodes.odcs.yaml
├── listened_audiobooks.odcs.yaml
└── README.md                         # updated: five products, privacy check
tests/
├── test_dbt_project_db.py            # test_no_ip_addr_column_past_staging removed (replaced by rule P1)
├── test_mart_contracts.py            # descriptions, one classification, contract-to-table match (names, order, types), rules per contract
└── test_privacy_marts.py             # classification versus real mart columns; rolled-back red proof
Makefile                              # lint-contract lints every contracts/*.odcs.yaml
docs/reference/architecture.md        # catalog becomes three dimensions; Phase 4 implemented
.claude/plans/implementation-plan.md  # Phase 4 text and file tree use the new names; checkpoint recorded
.specify/memory/constitution.md       # PATCH 1.0.4: product list in Principle II
README.md                             # status line: Phase 4 done, next Phase 5
```

**Structure Decision**: Reuse the existing `dbt/`, `contracts/` and `tests/` folders and the existing `make pr-check` path. No new tool, schema, role or workflow step.

## Complexity Tracking

| Deviation | Why | Simpler alternative rejected |
| --- | --- | --- |
| Principle II product list changes (`listened_catalog` becomes three products) | Owner decision in the clarify step (2026-12-01). Handled by the amendment task before any contract uses the names. | Keeping one `listened_catalog` contract: rejected by the owner, each type has its own key and attributes. |
