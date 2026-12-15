# Quickstart: validate, freeze, run, prove

Prerequisites: the Phase 4 state (database up, roles, sample loaded, `make dbt-build` green), `OPENROUTER_API_KEY` and `EVAL_MODEL` in `.env`, `uv sync`.

## 1. Owner exercise (✍️)

Edit `eval/questions.yaml` and write `eval/expected/q01.sql` to `q10.sql` (q11 and q12 expect a refusal). Review each query against the sample (`make psql`).

## 2. Validate and freeze

```bash
make eval-validate      # 12 questions, ids, every expected SQL runs as dbt; no model call
make eval-freeze        # writes eval/frozen.lock.json; commit it
```

Expected: `valid: 12 questions (10 query, 2 refusal)`, then `frozen: <fingerprint>`.

## 3. Run configuration A

```bash
make eval CONFIG=A      # about 2 to 4 minutes
```

Expected: `report written: eval/reports/config-A.md (...)`. Open the report: 12 entries, summary per verdict and per category, limitations. Run again: same structure and fingerprint, different date and possibly different answers.

## 4. Proofs (each is an automated test or a one-line manual attempt)

| Proof | How | Expected |
| --- | --- | --- |
| Agent cannot read raw | test with the real `agent` role: `select * from raw.spotify_streams` | refused `42501`, logged, run continues |
| Agent cannot write | `insert`/`drop` through the gateway | refused, logged |
| Row cap | `select * from marts.fct_listens` (2,000 rows) | 100 rows, `truncated: true` in log and report |
| Audit line has no value | run a query that selects names | file holds the query and the count, none of the values |
| Frozen set change | edit one word of one question, run | exit 3 naming that id; with `--allow-modified` the report header names it |
| Sample guard | automated: `check_sample` on a connection that inserted a non-sample `source_file` row in a rolled-back transaction | exit 4, no model call |
| Missing key | unset `OPENROUTER_API_KEY` | exit 2, no report |
| Model input | test inspects the system prompt and first message | question, catalog names and types, base instructions; no contract text |

## 5. Checkpoint

Write `eval/reports/config-A-analysis.md`: every question not correct, one-line cause, grouped by category (timezone, podcasts, nulls first). Update the docs (architecture reference, implementation plan, README). `make pr-check` green.
