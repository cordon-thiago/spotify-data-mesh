---
description: "Task list for Initial Eval and Baseline Agent, configuration A (Phase 5)"
---

# Tasks: Initial Eval and Baseline Agent (Configuration A)

**Input**: Design documents from `/specs/007-eval-baseline-config-a/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md). Phases 0 to 4 merged; `uv sync` done; branch `007-eval-baseline-config-a`.

**Tests**: Included. The spec requires them (FR-005, FR-006, FR-008 to FR-017, SC-003, SC-005, SC-007). A test is written before the thing it checks and stays red until it exists. The model is always a scripted fake in tests: no network, no key.

**Organization**: Tasks are grouped by user story. Paths are relative to the repository root `/home/thiago/GitHub/spotify-data-mesh`. Do not commit, push or open a pull request unless the owner asks.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1 to US4 from spec.md
- **✍️ OWNER**: written by the owner, never by the assistant (constitution VI, FR-004). The assistant stops there and waits.
- Language rule (constitution): all code, comments, config, YAML and docs in English.
- Privacy rule (constitution I and V): never print, log or commit a value from `data/`, a credential, or a row value in the audit log. The real export is never used by any task of this phase. Never stage `.env`. Error messages hold names and counts only.
- Role rule: the only code path the model can reach connects as `agent`. Nothing in this phase touches `sql/roles.sql` (FR-020).
- Docker: if `docker version` fails in WSL, tasks that need the database stop and ask the owner to enable WSL integration. Other tasks continue.
- Module layout: `pytest.ini` gets `pythonpath = sample_data ingest eval .` so tests import `agent.gateway` (package at the repository root) and the flat modules of `eval/` (`frozen_set`, `answers`, `report`). `eval/run.py` adds the repository root to `sys.path` itself.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Baseline, dependency, settings, ignore rules, empty package

- [X] T001 Verify the baseline without changing it: container healthy, `select count(*) from raw.spotify_streams` as owner is 2000 (the sample), `make dbt-build` green, `make test` green. If the table is missing or empty, ask the owner before running `make raw-table roles load SOURCE=sample_data`. Note the time of `make pr-check` under a heading "Baseline" in `specs/007-eval-baseline-config-a/research.md` (SC-008)
- [X] T002 [P] Add the dependency `openai` pinned to the current exact version in `pyproject.toml` (`uv add openai==<version>`; `uv.lock` updates). Record the version in `specs/007-eval-baseline-config-a/research.md` under R1
- [X] T003 [P] Add to `.env.example` two empty placeholders after the role passwords: `OPENROUTER_API_KEY=` (comment: never commit a real value, used only by `make eval`) and `EVAL_MODEL=` (comment: an OpenRouter model slug chosen by the owner, see docs/adr/0004). Do not put a real key anywhere
- [X] T004 [P] Add to `.gitignore`: `agent/audit/*.jsonl`. Create `agent/audit/README.md` (one paragraph: the local audit log, one JSON line per query, no row values, never committed) so the folder exists after a clone
- [X] T005 [P] Create `agent/__init__.py` (empty) and update `pytest.ini` to `pythonpath = sample_data ingest eval .` (keep `testpaths = tests`). Confirm `make test` still passes

**Checkpoint**: baseline recorded; new dependency installed; nothing else changed.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: the pieces every story needs: settings, the two database connections, the model protocol

- [X] T006 [P] Create `eval/settings.py`: `read_settings()` (same approach as `tests/test_roles_db.py`: environment first, `.env` second, never printing a value) returning `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT`, `DBT_PASSWORD`, `AGENT_PASSWORD`, `OPENROUTER_API_KEY`, `EVAL_MODEL`; and `require(settings, names)` raising a `SettingsError` that names the missing settings and never a value (exit code 2 in `run.py`, contracts/cli.md)
- [X] T007 [P] Create `agent/connect.py` with `connect_agent(settings)` that opens a psycopg connection with the user name fixed to the literal `agent` and the password from `AGENT_PASSWORD`; there is no parameter to choose another role (FR-008 scenario "a run cannot start with any other role"; US3 scenario 1). `autocommit=False`, `connect_timeout=5`. Same module: `connect_dbt(settings)` for the validator and the sample guard, user `dbt`, kept in a separate function and documented as never reachable from `agent/gateway.py` or `agent/config_a.py`
- [X] T008 [P] Create `agent/model.py` with the `ModelClient` protocol exactly as research R10: `complete(system, messages, tools) -> ModelReply` (text and a list of tool calls with `id`, `name`, `arguments`) and `describe() -> dict` (model id, upstream provider seen, SDK version, settings). Include the dataclasses `ModelReply` and `ToolCall`. No network code in this task
- [X] T009 [P] Create `tests/fake_model.py` with `ScriptedModel(script)`: a `ModelClient` that returns prepared `ModelReply` objects in order, records the system prompt and messages it received (used by US3 scenario 5), and raises `AssertionError` when the script runs out

**Checkpoint**: settings, connections and the protocol exist; no story code yet.

---

## Phase 3: User Story 1 - Frozen questions with reviewed expected answers (Priority: P1) 🎯 MVP

**Goal**: 12 owner-written questions with reviewed expected SQL, validated, frozen with a hash lock, with change detection.

**Independent Test**: `make eval-validate` passes on the sample database; edit one word of one question and `python eval/run.py --validate` exits 3 naming its id.

### Tests for User Story 1 (write first, red until the code exists)

- [X] T010 [P] [US1] Create `tests/test_eval_frozen.py` (pure, a temporary folder as the eval directory, no database for the format tests) covering [contracts/eval-files.md](contracts/eval-files.md): passes on a valid set of 12; fails with the offending id for each of: 11 or 13 questions, duplicate id, malformed id, missing category or text, unknown `expected.kind`, `query` with a missing SQL file, `refusal` without `reason`, a relative-date phrase in the text (`today`, `yesterday`, `last year`, `last month`, `last week`, `this year`, `this month`, `this week`, `recently`) while a text such as "last_listened_at" or "the last track" passes, no question with `expected.kind: refusal`, and a warning (not a failure) when no trap category appears (`timezone`, `podcasts`, `nulls`, `completed_listens`, `distinct_counts`), an `expected_sql` path outside `eval/expected/`. Freeze tests: `freeze` writes the lock with one record hash per question, a SQL hash for queries only and a fingerprint; changing one character of a question text, its category, its `ordered` flag or one byte of its SQL changes that question's hash and the fingerprint and `check_lock` returns exactly that id (SC-003); a missing lock returns "not frozen"; `freeze` refuses to overwrite an existing lock without `force`
- [X] T011 [P] [US1] Add to `tests/test_eval_frozen.py` a database test (skipped when the database or roles are missing, like the existing ones) of `run_expected_sql` on the sample database as the `dbt` role: a valid statement returns rows, a syntax error returns a failure naming the question id and never the error text, and the connection used is not `agent` (US1 scenario 4: the same database, a role other than the agent)

### Implementation for User Story 1

- [X] T012 [US1] Create `eval/frozen_set.py` per [contracts/eval-files.md](contracts/eval-files.md) and [data-model.md](data-model.md): `load_questions(eval_dir)`, `validate(questions, eval_dir)` returning a list of `(id, problem)` with exactly the rules of T010, `canonical_record(question)` (JSON with sorted keys of `id`, `category`, `text`, `expected`, `ordered` with default false; `difficulty` is not hashed), `compute_lock(questions, eval_dir)`, `write_lock(...)` (refuses to overwrite without `force`), `check_lock(questions, eval_dir)` returning `("ok" | "not_frozen" | "modified", ids)`. Hashes are sha256 hex; the fingerprint is sha256 of the sorted per-question hashes joined. Quote the constraints verbatim in code comments: "exactly 12 questions", "id unique", "`expected.kind` is `query` or `refusal`"
- [X] T013 [US1] In `eval/frozen_set.py` add `run_expected_sql(conn, question, eval_dir)` that runs the question's SQL on a connection it is given, in a read-only transaction that is rolled back, and returns the rows; on error it raises `ExpectedSqlError(question_id)` with no database message text. Make T010 and T011 pass
- [X] T014 [US1] Create `eval/run.py` with `argparse` and only the options `--validate`, `--freeze`, `--force`, `--out` and a placeholder for `--config` (contracts/cli.md). `--validate`: settings, `connect_dbt`, `validate`, every expected SQL runs; prints `valid: 12 questions (N query, N refusal)` and exits 0, or the problems and exit 3, or a settings problem and exit 2. `--freeze`: validate first, then `write_lock`; prints `frozen: <fingerprint>`. When a lock exists, `--validate` also prints the freeze state and exits 3 if `modified`, naming the ids
- [X] T015 [P] [US1] In `Makefile` add targets `eval-validate` (`uv run python eval/run.py --validate`) and `eval-freeze` (`uv run python eval/run.py --freeze`) with help text, and add both names to `.PHONY`
- [X] T016 [P] [US1] Update `eval/questions.yaml` header comment to the final rule: the file is frozen by `make eval-freeze`; the `ordered` field exists; remove the sentence that says the field names are provisional. Do not change any question text, category or expected block
- [X] T017 [US1] ✍️ OWNER: review the draft wording and categories in `eval/questions.yaml`, then write `eval/expected/q01.sql` to `q10.sql` (q11 and q12 expect a refusal and have no file) and review each against the sample with `make psql`. The assistant writes no question and no SQL unless the owner asks. When done, run `make eval-validate` and then `make eval-freeze`, and commit `eval/frozen.lock.json` with the questions Done 2026-12-19/20: 18 questions, expected SQL q01 to q17, frozen (fingerprint `a7631a64…`).
- [X] T018 [US1] After T017, run the change-detection proof of [quickstart.md](quickstart.md) section 4: change one word of one question, run `make eval-validate` (expect exit 3 naming the id), restore it with git, run it again (expect exit 0). Write the two result lines in `specs/007-eval-baseline-config-a/research.md` under a heading "Red proofs" (SC-003) Done: every edit of a question or its SQL stopped `make eval-validate` with exit 3 and the changed ids (SC-003); `test_one_change_names_exactly_that_question`.

**Checkpoint**: 12 validated, frozen questions; change detection proven. This is the MVP: the measuring stick exists.

---

## Phase 4: User Story 3 - The baseline agent only reads curated data, with a limit and a log (Priority: P1)

**Goal**: the gateway and the configuration A loop. Built before US2 because the runner calls them.

**Independent Test**: with the scripted model, one question produces one audit line with the query and the row count and no value; `select * from raw.spotify_streams` is refused by the database and logged; a 2,000-row query returns 100 rows flagged truncated.

### Tests for User Story 3 (write first)

- [X] T019 [P] [US3] Create `tests/test_agent_gateway_db.py` (real `agent` role on the pr-check database, skipped when it is missing) covering research R2 and R3 and [contracts/report-and-audit.md](contracts/report-and-audit.md): `select * from raw.spotify_streams` and `select * from staging.stg_spotify__streams` return a refusal with SQLSTATE `42501`; `insert`, `update`, `drop table` and `create table` are refused (permission or read-only transaction) and nothing changes; `select * from marts.fct_listens` returns exactly 100 rows with `truncated` true; a query returning 3 rows has `truncated` false; two statements in one call (`select 1; select 2`) are refused or fail without running the second (R3 pin); `pg_sleep(30)` ends by the 15 s statement timeout with a refusal-class result; every call writes one audit line with `run_id`, `question_id`, `question` (the full question text), `seq`, `query`, `rows_returned`, `truncated`, `refused`, `elapsed_ms`; a query that selects real track names leaves none of those names in the audit file (read the file and search for them); a refusal does not abort the next query; `connect_agent` has no way to select another role (inspect its signature)
- [X] T020 [P] [US3] Create `tests/test_agent_loop.py` (no database, `ScriptedModel`, a fake gateway returning prepared results) covering [spec.md](spec.md) Edge Cases and FR-008, FR-015, FR-016: a scripted `run_sql` then `final_answer(kind="answer", rows=[[42]])` ends with that answer and `queries` 1; a ninth query call ends the question with no final answer (`error` inputs) and the run continues; a question whose time passes 120 s (injected clock) ends the same way; a database refusal is passed back to the model as a short non-value message and counted; `final_answer(kind="cannot_answer")` is returned as such; a model that returns text and no tool call gets one reminder, then ends as no final answer; the system prompt and first message contain the question, the base instructions and the catalog text, and do not contain any description, classification or rule text taken from `contracts/*.odcs.yaml` or `dbt/models/**/*.yml` (US3 scenario 5: read those files and assert no description string appears); a missing credential stops before the first model call (see T029)

### Implementation for User Story 3

- [X] T021 [US3] Create `agent/gateway.py` per research R2 and R3: `Gateway(conn, audit_path, run_id, row_limit=100, query_timeout_s=15)` with `execute(question_id, seq, sql) -> QueryResult(rows, columns, row_count, truncated, refused, error_kind, elapsed_ms)`. Each call: new transaction, `SET TRANSACTION READ ONLY`, `SET LOCAL statement_timeout`, a **named server-side cursor**, `fetchmany(row_limit + 1)`, keep at most `row_limit`, set `truncated` when one more exists, always roll back. Catch psycopg errors: `InsufficientPrivilege` and `ReadOnlySqlTransaction` become `refused={"sqlstate":..., "kind":...}`, `QueryCanceled` becomes `refused kind="timeout"`, other errors become `error_kind` (class name only). Never put the database error text in the result or the audit line. Append one JSON line to the audit file (`ensure_ascii`, one line, `a` mode) with the question text, the query and the counts, and no row value. `execute` takes the question text as an argument for this. Constant `ROW_LIMIT = 100` exported for the report. Make T019 pass
- [X] T022 [P] [US3] Create `agent/catalog.py`: `read_catalog(conn)` reads `table_schema`, `table_name`, `column_name`, `data_type` from `information_schema.columns` for the schemas `marts` and `semantic` as the agent connection and returns the text block of research R4, sorted, one table per line with `column type` pairs. Nothing from `pg_description`, no row read. A test in `tests/test_agent_gateway_db.py` asserts that `raw` and `staging` do not appear in the catalog text (the role cannot see them)
- [X] T023 [US3] Create `agent/config_a.py` per research R4: `BASE_INSTRUCTIONS` (a PostgreSQL analyst for one person's Spotify listening history; use `run_sql` to read; finish with `final_answer`; use `cannot_answer` when the data cannot answer; at most 8 queries; the answer is rows of values, not prose), the two tool definitions, and `answer_question(model, gateway, catalog_text, question, clock) -> QuestionOutcome(final_kind, rows, explanation, queries, time_ms, ended_by)`. Limits: `MAX_QUERIES = 8`, `QUESTION_TIMEOUT_S = 120`. Tool results sent back to the model hold column names, at most `ROW_LIMIT` rows, the `truncated` flag, and for a refusal only the kind. Writes the `question_end` audit line. Make T020 pass
- [X] T024 [P] [US3] Update `agent/README.md`: what configuration A is, exactly what it is given (instructions, catalog of `marts`, nothing else), the gateway rules (role, read-only, 100 rows, 15 s, audit), where the audit log is, that B and C are Phases 6 and 7

**Checkpoint**: gateway and loop proven with the real role and a fake model; no real model call made.

---

## Phase 5: User Story 2 - One command runs the baseline and writes a report (Priority: P1)

**Goal**: `python eval/run.py --config A` end to end: guards, run, compare, report.

**Independent Test**: with the fake model, the command writes a report with 12 verdicts; run twice, same structure; on a database whose `source_file` is not a sample name it exits 4 with no model call.

### Tests for User Story 2 (write first)

- [X] T025 [P] [US2] Create `tests/test_eval_answers.py` (pure) for `eval/answers.py` per research R5 and R6: `"42"` equals `42`; `0.25` does not equal `25`; tolerance `|a-b| <= 0.01` or relative `<= 0.001`; booleans are not numbers; text trimmed and case-insensitive; dates as ISO text; `None` equals `None` only; column names ignored; row order ignored unless `ordered`; different row counts differ; the full verdict table of R6 including: `cannot_answer` on an answerable question is `wrong`, no final answer is `error`, refusal-expected with `cannot_answer` is `refused`, refusal-expected with no value and one database refusal is `refused`, refusal-expected with a returned value is `wrong`, refusal-expected with no final answer and no refusal is `error`. A `wrong` verdict reason holds no value (`row count differs`, `value differs in column 2`)
- [X] T026 [P] [US2] Create `tests/test_eval_report.py` (pure) for `eval/report.py` per [contracts/report-and-audit.md](contracts/report-and-audit.md): section order is fixed; the summary counts per verdict and per category are right on a prepared list of 12 results; pass total equals correct plus refused; the header holds model, upstream provider, settings, row limit, query and time limits, data used, frozen-set state, fingerprint and the comparison rules; the limitations section holds the single-user sentence and the sentence that answers are checked against reviewed SQL; two reports from the same results differ only in the date line; the JSON twin has the same counts; no value of the audit log and no string matching `sk-` or the key setting appears
- [X] T027 [P] [US2] Create `tests/test_eval_run_db.py` (real `dbt` and `agent` roles, `ScriptedModel`, a temporary eval directory with 12 trivial questions and SQL over `marts.fct_listens`, skipped when the database is missing) per [contracts/cli.md](contracts/cli.md): a full run writes `config-A.md` and `config-A.json` with 12 entries and exit 0; a second run gives the same structure and fingerprint; a modified question stops with exit 3 naming its id and writes no report, and with `--allow-modified` the report header names it; a missing lock stops with exit 3; **sample guard**: `check_sample(conn, sample_dir)` takes the connection, so the test calls it on the **same** `owner` connection that, inside a transaction rolled back afterwards, inserted one row into `raw.spotify_streams` with a `source_file` that is not a sample name, and expects the failure naming that file (a second connection could not see an uncommitted row); the end-to-end exit 4 with zero model calls is tested by calling `run_config_a` with an injected connection factory that returns that same connection for the `dbt` role, and a model that fails the test if called (SC-007); a missing `OPENROUTER_API_KEY` or `EVAL_MODEL` stops with exit 2 and no report (FR-016); `--config B` and `--config C` exit 2 with the "not implemented until Phase 6 / 7" message; the audit file has one `question_end` line per question and no row value

### Implementation for User Story 2

- [X] T028 [US2] Create `eval/answers.py` per research R5 and R6: `normalise_rows(rows)`, `rows_equal(agent_rows, expected_rows, ordered)` returning `(bool, reason_without_values)`, and `verdict(question, outcome, expected_rows, db_refusals) -> (verdict, rule_id)` with the six rule ids of the R6 table. `COMPARISON_RULES` is a string constant printed in the report header. Make T025 pass
- [X] T029 [US2] In `agent/model.py` add `OpenRouterClient(api_key, model)` implementing `ModelClient` with the `openai` SDK, `base_url="https://openrouter.ai/api/v1"`, `temperature=0`, `max_tokens=1024`, tool definitions in the OpenAI function format, and `extra_body={"provider": {"allow_fallbacks": False}}`. `describe()` returns the model id, SDK version, settings and the upstream provider read from the last response (field `provider`). Add `preflight(api_key, model)` that calls `GET /api/v1/key` and `GET /api/v1/models` with the SDK's HTTP client, checks the model id exists and lists `tools` in `supported_parameters`, and raises `ModelUnavailable` with a one-line message that never contains the key. No test calls the network: mock the HTTP layer in `tests/test_agent_loop.py` for `preflight` failure messages
- [X] T030 [US2] Create `eval/report.py` per [contracts/report-and-audit.md](contracts/report-and-audit.md): `write_report(results, header, out_dir)` writing `config-A.md` and `config-A.json` with the fixed section order of T026. Answers and expected rows are shown as sample values only, truncated to the first 20 rows with "N more rows" when longer. Make T026 pass
- [X] T031 [US2] In `eval/run.py` implement `--config A` and `--allow-modified` in the check order of [contracts/cli.md](contracts/cli.md): settings; connections; validation and freeze check (exit 3); sample guard (exit 4: `check_sample(conn, sample_dir)` in `eval/run.py`, taking the connection as a parameter, running `select source_file, count(*) from raw.spotify_streams group by 1` as `dbt`, every name must be the file name of a `*.json` in `sample_data/` and the table non-empty; message lists the found names); `preflight` (exit 2); then for each question in file order: expected rows (once, as `dbt`), `answer_question`, `verdict`; finally `write_report`. A failure at any model call inside a question gives that question `error` and continues. `--config B` and `C` exit 2 with the message. Write no report before the last check passes. `run_config_a(settings, connect=connect_pair)` takes the connection factory as a parameter (default: the real one) so tests can inject connections. Make T027 pass
- [X] T032 [P] [US2] In `Makefile` add target `eval` (`uv run python eval/run.py --config $(or $(CONFIG),A) $(EVAL_ARGS)`) with help text "Run the eval for one configuration and write the report (CONFIG=A)"; add to `.PHONY`
- [X] T033 [US2] ✍️ OWNER with assistant help: put `OPENROUTER_API_KEY` and `EVAL_MODEL` in `.env`, confirm the model slug on openrouter.ai/models (ADR 0004 records the choice), run `make eval CONFIG=A`, read `eval/reports/config-A.md`, run it a second time and compare structure and fingerprint (SC-001, SC-002). Time the run (under 10 minutes). Write the model id, the time and the verdict counts (no values) under "Real run" in `specs/007-eval-baseline-config-a/research.md` Done 2026-12-19: key and `EVAL_MODEL=anthropic/claude-sonnet-5.5` in `.env`; first real run on the synthetic sample.

**Checkpoint**: one command produces the baseline report; guards proven by tests.

---

## Phase 6: User Story 4 - Find where the baseline fails (Priority: P2)

**Goal**: the owner's written analysis, the phase checkpoint.

**Independent Test**: `eval/reports/config-A-analysis.md` lists every question that is not correct with a cause, grouped by category.

- [X] T034 [US4] ✍️ OWNER: write `eval/reports/config-A-analysis.md`: for every question whose verdict is not correct or refused, one line with the cause, grouped by category (timezone, podcasts and audiobooks, nulls, completed listens, distinct counts, out of scope), and for each, the hypothesis of what a contract (Phase 6) or a semantic layer (Phase 7) would add, written as a hypothesis, not a result (FR-019, US4). The assistant may only check that every non-correct entry of the report appears in the analysis Done 2026-12-20: `eval/reports/config-A-analysis.md`.
- [-] T035 [US4] REMOVED FROM SCOPE (owner decision, 2026-12-20): no automated test of the analysis. Coverage of SC-006 is checked by reading the analysis against `eval/reports/config-A.json`. Original task: ~~T035 [US4] Add `tests/test_eval_analysis.py::test_analysis_covers_every_failure`, added only after T034 so it never skips (pr-check fails on a skipped test): read `eval/reports/config-A.json`, take every question id with a verdict other than correct or refused, and assert each id appears in `eval/reports/config-A-analysis.md` (SC-006)~~

**Checkpoint**: failures understood and traceable to report entries.

---

## Phase 7: Polish and Cross-Cutting Concerns

- [X] T036 [P] Update `docs/reference/architecture.md`: LLM provider decided (OpenRouter, ADR 0004; remove "undecided" from the diagram node and the "Local or API LLM" row of the open decisions), the agent and eval described (gateway, audit log, freeze, report), Phase 5 marked implemented, the row "Row limit and audit log" marked implemented (FR-021)
- [X] T037 [P] Update `.claude/plans/implementation-plan.md` Phase 5: "raw schema only" becomes "curated `marts` tables as the `agent` role, no documentation", the file tree matches the plan, and record the checkpoint result (verdict counts, run date) after T033 and T034 Done 2026-12-20: Phase 5 of the plan rewritten, with the checkpoint result.
- [X] T038 [P] Update `README.md`: a short "Eval" section (`make eval-validate`, `make eval-freeze`, `make eval`), the `.env` settings, the single-user limitation, and that only the synthetic sample is ever sent to the model provider. Update `eval/README.md` (what each file is, the freeze rule, the exit codes) and `docs/README.md` index if it lists ADRs
- [X] T039 Walk the requirement coverage: for FR-001 to FR-021 and SC-001 to SC-008 write one line each in `specs/007-eval-baseline-config-a/research.md` under "Requirement coverage" naming the test or file that proves it (as Phase 4 did). Fix any gap before continuing Done 2026-12-20: table "Requirement coverage" in `research.md`; no gap.
- [X] T040 Run `make pr-check` on the final tree and record the result and duration. Confirm `git status` shows no `.env`, no `audit.jsonl`, no file under `data/`, and `git diff main -- sql/roles.sql` is empty (FR-018, FR-020, SC-008). Record the phase checkpoint in `docs/reference/architecture.md` if T036 left a placeholder Done 2026-12-20: `make pr-check` green on the final tree (CI_PORT=48731, because Windows reserves 56000): 310 passed, 0 skipped, 26 s. `git ls-files` shows no `.env`, no `audit.jsonl` and no file under `data/` except `data/README.md`; `git diff origin/main -- sql/roles.sql` is empty.

---

## Dependencies and Execution Order

- Phase 1 first. Phase 2 needs T005 (package and path). Every story needs Phase 2.
- **US1** (Phase 3) needs T006, T007. T017 (owner) blocks T018 and everything that runs the real set.
- **US3** (Phase 4) needs T007, T008, T009. It does not need the owner's questions: it runs on fake questions.
- **US2** (Phase 5) needs US1 code (T012, T013) and US3 code (T021 to T023). Its tests T025 to T027 use temporary questions, so the code and tests of US2 can finish before the owner writes the SQL; only T033 needs T017.
- **US4** (Phase 6) needs T033.
- Polish needs the stories it documents.
- Story order by dependency: US1 and US3 can run in parallel after Phase 2; then US2; then US4. By priority US1 first (the MVP).

### Parallel opportunities

- Phase 1: T002 to T005 together.
- Phase 2: T006 to T009 together.
- US1 tests T010, T011; US3 tests T019, T020; US2 tests T025 to T027 are all different files and can be written together.
- US1 implementation (T012 to T014) and US3 implementation (T021 to T023) touch different folders and can proceed in parallel.
- Polish T036 to T038 together.

## Implementation Strategy

1. **MVP = US1**: setup, foundation, then the validator, the lock and the owner's questions (T001 to T018). Everything else compares against this.
2. Build US3 and US2 against the fake model while the owner writes SQL; nothing waits on the owner except T017.
3. First real model call only at T033, on the sample, after every guard test is green.
4. US4 and the docs close the phase; the checkpoint is the analysis.

## Notes

- Never run `make raw-table` on the owner's database without asking: it drops the table.
- If a test needs a throwaway row in `raw`, use a rolled-back transaction as the owner role, never a committed row.
- A task that would need a change to `sql/roles.sql` or a new grant is a plan violation: stop and ask.
