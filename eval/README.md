# eval

The evaluation harness (Phases 5 to 8).

| Path | What it is |
| --- | --- |
| `questions.yaml` | the 18 questions (at least 12 required), written and reviewed by the owner |
| `expected/qNN.sql` | the reviewed SQL that produces each expected answer (none for refusal questions) |
| `frozen.lock.json` | the freeze: a hash per question and one fingerprint, written by `make eval-freeze`, committed |
| `run.py` | the command (`--validate`, `--freeze`, `--config A`) |
| `frozen_set.py`, `answers.py`, `report.py`, `settings.py` | validation and freeze, answer comparison and verdicts, the report, settings |
| `reports/` | `config-A.md` and `.json`, and the owner's `config-A-analysis.md` |

## The freeze rule

A question set is frozen once, after review. Any later change to a question, its category, its `ordered` flag or its SQL is detected by id, and a run stops with exit code 3 until the owner freezes again on purpose (`--freeze --force`). `--allow-modified` runs anyway and the report names the modified questions.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | done |
| 2 | a setting, option, database connection or the model is missing |
| 3 | the set is invalid, not frozen, or modified |
| 4 | the database does not hold only the synthetic sample (no model call is made) |

A run that stops writes no report. Messages hold names and counts, never a value or the key. Details: `specs/007-eval-baseline-config-a/contracts/cli.md`.
