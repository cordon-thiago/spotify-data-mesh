# agent

The AI agent that answers questions about the listening history, in three configurations: A (raw SQL over the curated tables, Phase 5), B (SQL plus contract descriptions, Phase 6) and C (semantic layer only, Phase 7). It always runs as the `agent` database role.

## Configuration A

The baseline. The model is given exactly two things: a short set of instructions (a PostgreSQL analyst, use `run_sql`, finish with `final_answer`, say `cannot_answer` when the data cannot answer, at most 8 queries) and the catalog of the curated tables (`marts`, and `semantic` when it has tables): table names, column names and types. It gets no description, no classification, no business rule and no example. Those are what Phases 6 and 7 add, one at a time.

| File | What it is |
| --- | --- |
| `config_a.py` | the instructions, the two tools and the loop for one question |
| `gateway.py` | the only path to the database |
| `catalog.py` | builds the catalog text, read as the `agent` role |
| `connect.py` | the `agent` connection (the role is fixed, there is no parameter to change it) |
| `model.py` | the model protocol and the OpenRouter client |

## Gateway rules

- The connection is the `agent` role: SELECT on `marts` and `semantic` only. `raw` and `staging` are refused by the database.
- Every query runs in a read-only transaction with a 15 s statement timeout, through a server-side cursor, and is rolled back.
- At most 100 rows come back; a longer result is cut and flagged `truncated`.
- One statement per call.
- Every query writes one line to the local audit log `agent/audit/audit.jsonl`: run, question, SQL text, row count and flags, never a row value. The file is ignored by git.
- A refusal or a failed query is passed back to the model as a short message with no database text, and never ends the run.

B and C are Phases 6 and 7. Run the eval with `make eval` (see `eval/README.md`).
