# Data Model: Initial Eval and Baseline Agent (Configuration A)

No database object is created. These are the files and records of the eval; their formats are in [contracts/](contracts/).

## Eval question (`eval/questions.yaml`, owner-written)

| Field | Required | Rule |
| --- | --- | --- |
| `id` | yes | `qNN`, unique, at least 12 in the set (18 today) |
| `category` | yes | one of: `basics`, `nulls`, `podcasts`, `distinct_counts`, `metrics`, `completed_listens`, `timezone`, `complex_query`, `out_of_scope` (the owner may add a name; the report groups by whatever appears) |
| `difficulty` | no | `easy`, `medium`, `hard`, `unanswerable`; informational |
| `text` | yes | the question exactly as the agent receives it; no relative dates |
| `expected.kind` | yes | `query` or `refusal` |
| `expected_sql` | when `kind: query` | path under `eval/`, for example `expected/q01.sql`; the file exists and runs |
| `expected.reason` | when `kind: refusal` | why the right outcome is a refusal; not sent to the agent |
| `ordered` | no, default false | true when row order is part of the answer |

## Frozen set (`eval/frozen.lock.json`, written by `--freeze`)

`fingerprint` (sha256 of the sorted per-question hashes), `frozen_at` (date), and per question: `id`, `record_hash` (canonical question fields), `sql_hash` (bytes of the expected SQL; absent for refusals). Changing any field of a question or any byte of its SQL changes that question's hash and the fingerprint.

## Run

`run_id` (UTC timestamp), `config` (`A`), model id and settings, SDK version, `row_limit`, `max_queries` (8), `question_timeout_s` (120), data used (source files and row counts), frozen-set state (`ok` or `MODIFIED: ids`), fingerprint.

## Audit entry (`agent/audit/audit.jsonl`, local only)

One line per executed query: `run_id`, `question_id`, `question` (the question text, on every line), `seq`, `query`, `rows_returned`, `truncated`, `refused` (with the SQLSTATE and the error class, not the message text if it could hold a value), `elapsed_ms`. One line per question end: `event: question_end`, `verdict_inputs` (final kind, number of queries). **No row value ever.**

## Verdict

`correct`, `wrong`, `refused` or `error`, plus `rule` (the row of the table in research R6 that produced it) and, for `wrong`, a short non-value reason (`row count differs`, `value differs in column 2`).

## Report (`eval/reports/config-A.md` and `.json`)

Header (run, model, settings, data used, frozen-set state, comparison rules, limits, single-user limitation), summary (counts per verdict, per category, pass count), one entry per question (category, question, expected kind, generated queries with row counts and truncation, agent answer, expected answer, verdict, rule). Layout in [contracts/report-and-audit.md](contracts/report-and-audit.md).

## Failure analysis (`eval/reports/config-A-analysis.md`, owner-written)

Per category, per failing question: one-line cause and, as a hypothesis, which later phase should fix it (contract, Phase 6; semantic layer, Phase 7).
