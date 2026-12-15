# Contract: the eval command

`python eval/run.py` (also `make eval`, `make eval-validate`, `make eval-freeze`). Reads database settings, `OPENROUTER_API_KEY` and `EVAL_MODEL` from the environment (`.env`).

| Option | Meaning |
| --- | --- |
| `--config A` | run configuration A over the frozen set; `B` and `C` exit 2 with "not implemented until Phase 6 / 7" |
| `--validate` | no model call: check the set (12 questions, unique ids, categories, every expected SQL present and running as `dbt`, refusal questions have a reason); with a lock, also check the freeze |
| `--freeze` | after a passing validation, write `eval/frozen.lock.json`; refuses to overwrite an existing lock unless `--force` is also given |
| `--allow-modified` | run although the set differs from the lock; the report header names the changed questions |
| `--out DIR` | report folder (default `eval/reports`) |

## Order of checks for `--config A` (stop at the first failure, write nothing before the last check passes)

1. Settings present; connect as `dbt` and as `agent` (the `agent` connection is the only one the model can reach).
2. Set valid (format rules), lock present, fingerprint equal (or `--allow-modified`).
3. Sample guard (research R8), then every expected SQL runs as `dbt` (so no SQL runs on a database that is not the sample).
4. Credential present and model reachable (research R10).
5. Run the questions in file order; write the report at the end.

## Exit codes and messages

| Code | When | One-line message |
| --- | --- | --- |
| 0 | report written | `report written: eval/reports/config-A.md (N correct, N refused, N wrong, N error)` |
| 2 | setting, key, model, option or database missing | what is missing and how to fix it |
| 3 | set invalid, not frozen, or modified | the question ids and what is wrong |
| 4 | database does not hold only the sample | `database does not hold the synthetic sample (found source files: ...)`; no model call made |

A run that stops with code 2, 3 or 4 writes no report. Messages hold names and counts, never a value or the key.
