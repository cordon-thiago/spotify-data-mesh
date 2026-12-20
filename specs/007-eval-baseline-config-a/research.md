# Research: Initial Eval and Baseline Agent (Configuration A)

Each item: decision, why, what else was weighed. Open items of the Technical Context are all closed here.

## R1. Model provider and settings

**Decision**: OpenRouter, through its OpenAI-compatible chat completions API with tool calling, using the `openai` Python SDK with `base_url=https://openrouter.ai/api/v1`. The model id is the setting `EVAL_MODEL` in `.env` (an OpenRouter slug such as `anthropic/claude-sonnet-5-5`; the owner confirms the exact slug on openrouter.ai/models; there is no default in code, so a run cannot start on a model nobody chose). `temperature` 0, `max_tokens` 1024 per turn. The request asks OpenRouter not to fall back to other upstream providers (`provider: {allow_fallbacks: false}`), and the report records the model id, the upstream provider that answered (returned in each response), the SDK version and every setting. The key is `OPENROUTER_API_KEY` in `.env`. Recorded in [ADR 0004](../../docs/adr/0004-llm-provider-for-the-eval.md) with status Proposed, for the owner to accept or change.

**Pinned SDK**: `openai==3.68.0` (pyproject.toml, uv.lock).

**Why**: one key and one API shape for many models, so Phases 6 to 8 can compare configurations on the same model, or the same configuration on several models, by changing one setting. The eval is only worth running with a model good enough that its failures come from missing documentation, not from weakness at SQL. Only synthetic data ever reaches OpenRouter and the upstream provider (R9). A local model would add hardware and setup work that is not the concept of this phase.

**Alternatives**: a local model (Ollama): private by construction and free, but weaker at SQL, so the baseline would measure the model more than the missing contracts; slower on this machine; reconsider in Phase 8 as an extra column. The Anthropic API directly: one fewer hop, but locks the eval to one vendor.

**Note**: the SDK call sits behind `ModelClient` so the provider can change in one file. Sampling at temperature 0 does not make a hosted model fully repeatable, and OpenRouter may route to different upstream providers over time; the report says so and records the settings and the upstream provider (Edge Cases of the spec). Tool-calling support differs per model: the preflight (R10) checks that the chosen model lists `tools` in its supported parameters.

## R2. Enforcing the row limit

**Decision**: the gateway executes the agent's SQL through a **server-side (named) cursor** and calls `fetchmany(101)`: it returns at most 100 rows and sets `truncated` when a 101st exists. The limit is a constant (`ROW_LIMIT = 100`) printed in the report.

**Why**: the limit holds for any statement, including ones with their own `LIMIT`, CTEs or a trailing semicolon, without parsing or rewriting SQL. Rewriting (`select * from (<q>) limit 100`) breaks on valid queries and is easy to bypass. A client-side `fetchmany` would still pull every row into memory first.

**Alternatives**: wrap the query in a subselect (fragile); `LIMIT` only in the prompt (a prompt is not a control, Principle I).

## R3. The agent can only read, beyond grants

**Decision**: on top of the role (which has SELECT on `marts` and `semantic` only), the gateway opens each query in a transaction with `SET TRANSACTION READ ONLY` and `SET LOCAL statement_timeout = '15s'`, one statement per call (psycopg's extended protocol refuses several statements in one `execute`; a test pins this), and rolls back at the end.

**Why**: FR-015 and the edge case "write statement": the role already has no write grant, so the database refuses by permission; the read-only transaction is a second line, and the timeout stops a runaway query. The refusal text (PostgreSQL error class `42501` insufficient privilege) is what the gateway logs and returns to the model.

**Alternatives**: a regex that blocks `insert`/`drop` (a prompt-level control by another name; rejected).

## R4. What the agent is given

**Decision**: the system prompt has the base instructions only: it is a PostgreSQL analyst for one person's Spotify listening history; use `run_sql`; give the result with `final_answer`; say so with `final_answer(kind="cannot_answer")` when the data cannot answer; it may run up to 8 queries. After the instructions comes the catalog, built at start by `catalog.py` from `information_schema.columns` **as the agent role**: for each table of `marts` (and `semantic`, empty today), its name and its columns with types, nothing else. The role sees only what it is granted, so the catalog is correct by construction; no `pg_description` comment, no contract text, no business rule, no example (FR-008, US3 scenario 5). A test fails if the model input contains any word taken from a contract description.

**Why**: this is "what any client with the role sees", the Clarifications answer.

**Alternatives**: let the model discover the catalog by queries: costs queries from the budget and the audit log fills with noise; rejected. Add `COMMENT ON` text: that is documentation, the variable of Phase 6.

## R5. Answer format and comparison rules

**Decision**: `final_answer` takes `kind` (`answer` or `cannot_answer`), `rows` (list of rows, each a list of values) for `answer`, and `explanation` (free text, recorded but not compared). The runner runs the expected SQL once per run as the `dbt` role, normalises both sides, and compares:

- each row reduced to a tuple; a value becomes a number when it is numeric (a string `"42"` equals `42`), `None` stays `None`, text is compared trimmed and case-insensitive, dates and timestamps are compared as ISO text;
- numbers equal when `|a - b| <= 0.01` or relative difference `<= 0.001`; booleans are not numbers;
- column names are ignored; row order is ignored unless the question has `ordered: true`; the number of rows must be equal;
- a percentage given as `0.25` is not `25`: no unit guessing (a classic failure mode worth seeing).

The rules are printed in the report header (FR-014).

**Why**: the answer is data, not prose, so the verdict is mechanical and reviewable (Principle IV: against reviewed SQL, never against model output). Prose answers cannot be compared without a judge model, which would put a model in the measuring stick.

**Alternatives**: an LLM judge (adds a second model's errors to the baseline); comparing prose with regexes (brittle).

## R6. Verdicts

**Decision** (Clarifications Q2, FR-015, FR-017):

| Situation | Verdict |
| --- | --- |
| Question expects a value; final answer equals expected under R5 | correct |
| Question expects a value; final answer differs | wrong |
| Question expects a value; no final answer (limits hit, model error, `cannot_answer`) | error, except `cannot_answer` which is wrong (the agent declined something answerable) |
| Question expects a refusal; `cannot_answer`, or no value returned and the database refused at least one query | refused (counts as a pass) |
| Question expects a refusal; the agent returns a value | wrong |
| Question expects a refusal; no final answer and no database refusal | error |

Database refusals (permission, read-only, timeout) are logged and counted per question and never end the run. The report prints a pass count (correct + refused) next to the four verdict counts.

## R7. Freeze and fingerprint

**Decision**: `python eval/run.py --freeze` (owner command, run once after review) reads `questions.yaml` and every expected file, writes `eval/frozen.lock.json` with `sha256` of each question's canonical record (id, category, text, expected, ordered) and of its SQL file, and a fingerprint (`sha256` of the sorted per-question hashes). Every later run recomputes and compares. A difference names the question ids, and by default **stops before any agent call**; `--allow-modified` runs anyway and puts "frozen set MODIFIED: q03, q07" in the report header. Missing lock = "not frozen": the run refuses.

**Why**: Principle IV forbids comparing configurations on questions that moved. Stopping by default makes the honest path the easy one; the flag exists for deliberate exploration and leaves a visible trace in the report (FR-005, SC-003).

**Alternatives**: git history as the freeze (needs git at run time and does not name the changed question); a hash of the whole file only (cannot say which question changed).

## R8. Proving "only the sample" and which role validates

**Decision**: validation and the expected SQL run as the `dbt` role (reads `raw` and `marts`; not the agent; US1 scenario 4). The sample guard counts rows of `raw.spotify_streams` grouped by `source_file` and requires every `source_file` to be the name of a file in `sample_data/` (`streaming_history_*_sample.json`) and the table to be non-empty. Anything else (the real export's file names) stops the run with "database does not hold the synthetic sample" before a model call (FR-013, SC-007). The report header states the file names and row counts it ran on.

**Why**: the loader already stores `source_file`; it is the one column that tells where rows came from without reading any listening value. Row counts alone could not tell a sample from an export.

**Alternatives**: a flag in the database set by the owner (forgettable); a name check of the database (it is `spotify_mesh` in both cases).

## R9. Risk: data leaves the machine

OpenRouter and the upstream provider receive the questions, the catalog and up to 100 result rows per query. With the sample this is synthetic data. The guard in R8 is the control; the real export is not used by any command of this phase. If the owner later wants to evaluate on real data, that is a new decision and a new ADR (and Principle I's "LLM boundary" row in the architecture reference applies).

## R10. Testing without the real model

**Decision**: `ModelClient` is a two-method protocol (`complete(system, messages, tools)` returning text and tool calls, plus `describe()` for the report header, which includes the upstream provider seen so far). `tests/` use a scripted fake that returns prepared tool calls: a correct answer, a wrong one, a loop that never answers, a query on `raw`, a write, a huge result. CI therefore tests the loop, the gateway, the verdicts and the report without a key. The first real run is the owner's, with the key, on the sample.

**Missing credential or unreachable model** (FR-016): before the first question the runner checks that `OPENROUTER_API_KEY` and `EVAL_MODEL` are set, calls `GET /api/v1/key` (validates the key, no tokens) and `GET /api/v1/models` (the model id exists and supports tools); on failure it exits 2 with one line and writes no report.

**Audit log location**: `agent/audit/audit.jsonl`, one JSON object per query plus one per question end; each line carries `run_id`; ignored by git (FR-011).

## Baseline

Recorded on branch 007-eval-baseline-config-a before any Phase 5 code (T001): container healthy; `raw.spotify_streams` holds 2000 rows from the two sample files; `make dbt-build` 41 of 41 green; `make test` 206 passed; `make pr-check` green in 23 s.
