# Implementation Plan: Initial Eval and Baseline Agent (Configuration A)

**Branch**: `007-eval-baseline-config-a` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/007-eval-baseline-config-a/spec.md`

## Summary

Phase 5 adds the measuring stick and the first thing measured. The stick is a frozen set of 12 questions (`eval/questions.yaml`) with reviewed expected SQL (`eval/expected/qNN.sql`), written by the owner, plus a lock file (`eval/frozen.lock.json`) with one hash per question and a fingerprint of the whole set. The thing measured is configuration A: a small tool-use loop (`agent/`) in which a model sees the question, the base instructions and the database catalog of the `marts` schema (table, column and type names) and nothing else. It has two tools: `run_sql` and `final_answer`. Every query goes through one gateway that connects as the `agent` role, runs in a read-only transaction with a statement timeout, reads at most 100 rows through a server-side cursor, flags truncation, and writes one audit line (question, query, row count, no value). One command, `python eval/run.py --config A`, validates the frozen set with a non-agent role (`dbt`), refuses to run unless the database holds only the synthetic sample, runs every question, compares each answer with the expected result under written rules, and writes `eval/reports/config-A.md` (and a `.json` twin). The failure analysis is the owner's document and the checkpoint. The model is reached through OpenRouter, decided in [ADR 0004](../../docs/adr/0004-llm-provider-for-the-eval.md) (synthetic data only). Choices are in [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.12 (existing); SQL (PostgreSQL 16); YAML; Make.

**Primary Dependencies**: `psycopg[binary]` 3.3.6 and `PyYAML` (already present). New: `openai` (the OpenAI-compatible Python SDK, pointed at OpenRouter's base URL), pinned in `pyproject.toml`. No framework, no agent library: the loop is about 80 lines and is the thing being learned.

**Storage**: PostgreSQL 16, read only. No schema, role or grant change (FR-020). New local files: `agent/audit/audit.jsonl` (git-ignored), `eval/frozen.lock.json` and `eval/reports/` (committed, sample data only).

**Testing**: pytest. The model is behind a small `ModelClient` protocol, so tests use a scripted fake: no network, no key, no cost. Database tests use the real `agent` and `dbt` roles on the throwaway `pr-check` database and skip when it is missing, as the existing ones do. The real model is exercised only by the owner's `make eval`.

**Target Platform**: Linux / WSL2 locally; `ubuntu-latest` in CI through `make pr-check` (no model call in CI, no key in CI).

**Project Type**: Python CLI plus a library package (`agent/`), inside the existing repository.

**Performance Goals**: full run of 12 questions under 10 minutes (SC-001); expected: about 2 to 4 minutes. Validation without a model call under 10 s.

**Constraints**: connects only as `agent` (Principle I); 100-row limit and local audit log on every query; no contract, description or rule in the model input (FR-008); only the synthetic sample (FR-013); the audit log, the key and any real value stay out of git (FR-018); `sql/roles.sql` unchanged (FR-020); everything in English.

**Scale/Scope**: 12 questions, 2,000 sample rows, at most 8 queries and 120 s per question, one run per configuration.

**Open items resolved in research.md**: model provider and settings, how the row limit is enforced, how a read-only agent is guaranteed beyond grants, answer format and comparison rules, freeze and fingerprint, how "only the sample" is proved, which role validates the expected SQL, verdict logic, how the real model stays out of CI.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
| --- | --- | --- |
| I. Privacy by Permission | PASS | The agent connection factory has no other role to choose: it reads only `AGENT_PASSWORD`, user name fixed to `agent`. Reads of `raw` and `staging` are refused by the missing grant, never by the prompt (FR-008, tested with a real refusal). Row limit and audit log are in the one gateway every query passes through. The LLM boundary is closed by using only the synthetic sample (FR-013). |
| II. Contracts as Code | PASS (not applicable) | Config A deliberately receives no contract. No contract changes. |
| III. Layered, Tested Transformations | PASS (not applicable) | No dbt change. |
| IV. Frozen, Reproducible Eval | PASS | Questions frozen with a hash lock before any run; expected answers from reviewed SQL, never model output; `python eval/run.py --config A` regenerates the report; the report states the single-user limitation. `--config B` and `C` exit with "not implemented until Phase 6 / 7". |
| V. Reproducible Without Personal Data | PASS | Whole eval runs on `sample_data/`; the run refuses a database that holds anything else; the key lives in `.env` (ignored); `audit.jsonl` is ignored. |
| VI. Learning-First Phased Delivery | PASS | One concept (a measurable baseline), one deliverable (the report), one checkpoint (failure analysis). The questions, the expected SQL and the failure analysis are ✍️ for the owner; the assistant builds the validator, the loop and the report. |
| Technology constraints | PASS | Python for the agent and the eval, as listed. "LLM local vs API" ADR is required and is ADR 0004. |
| Quality gates | PASS | New code is linted by the existing hooks; new tests run in `make pr-check`. |

**Post-design re-check**: unchanged. One point to watch, recorded as a risk in research.md (R9): the model provider receives the questions and sample rows. This is acceptable only because the data is synthetic, and the plan makes that mechanical (FR-013), not a habit. Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/007-eval-baseline-config-a/
├── plan.md              # This file
├── research.md          # Decisions, alternatives, risks (R1 to R10)
├── data-model.md        # Frozen set, run, audit entry, verdict, report
├── quickstart.md        # Validate, freeze, run, red proofs, checkpoint
├── contracts/
│   ├── cli.md           # python eval/run.py: options, exit codes, messages
│   ├── eval-files.md    # questions.yaml, expected SQL, frozen.lock.json
│   └── report-and-audit.md  # report layout, comparison rules, audit-log line
├── checklists/requirements.md
└── tasks.md             # created by /speckit-tasks
```

### Source Code (repository root)

```text
agent/
├── __init__.py
├── gateway.py        # agent-role connection, read-only txn, timeout, 100-row cap, refusal capture, audit write
├── catalog.py        # reads table, column and type names of marts as the agent role
├── model.py          # ModelClient protocol + OpenRouter implementation (key from env, model id and settings recorded)
├── config_a.py       # the loop: instructions, run_sql / final_answer tools, query and time limits
├── audit/            # audit.jsonl lives here (git-ignored); README tracked
└── README.md         # updated: what A is, what it is given, how to run
eval/
├── questions.yaml    # ✍️ owner; 12 questions, frozen
├── expected/         # ✍️ owner; q01.sql .. q10.sql (q11, q12 expect a refusal and have no file)
├── frozen.lock.json  # written by `python eval/run.py --freeze`; committed
├── frozen_set.py     # load, validate, hash, compare to the lock
├── answers.py        # normalise and compare an agent answer with the expected result; verdict
├── report.py         # markdown and json writer
├── run.py            # CLI: --config A, --validate, --freeze, --allow-modified
├── reports/          # config-A.md, config-A.json (committed after the owner's run)
└── README.md         # updated
tests/
├── test_eval_frozen.py      # format, 12 questions, ids, hash lock, change detection (fixture dir, no model)
├── test_eval_answers.py     # comparison rules and verdict table (pure, no database)
├── test_eval_report.py      # report structure, counts, no secrets (pure)
├── test_agent_gateway_db.py # real agent role: refusal on raw/staging/writes, row cap, truncation flag, audit line has no value
├── test_agent_loop.py       # scripted fake model: limits, error and refusal verdicts, missing credential stops the run
└── test_eval_run_db.py      # real roles: sample guard refuses a non-sample database, end to end with a fake model
docs/adr/0004-llm-provider-for-the-eval.md   # OpenRouter on synthetic data; settings recorded
docs/reference/architecture.md               # LLM provider decided; eval and agent described; Phase 5 implemented
.claude/plans/implementation-plan.md         # Phase 5 text: marts, not raw; checkpoint recorded
Makefile                                     # eval-validate, eval-freeze, eval targets
.env.example                                 # OPENROUTER_API_KEY and EVAL_MODEL placeholders
.gitignore                                   # agent/audit/*.jsonl
pyproject.toml, uv.lock                      # + openai
```

**Structure Decision**: the layout the constitution already names (`agent/`, `eval/`, `eval/expected/`, `eval/reports/`). `agent/` is a package, not a script, because Phases 6 and 7 add configurations B and C on top of the same gateway, audit log and loop; only the instructions and the tools differ.

## Complexity Tracking

None. No constitution deviation. One new dependency (`openai`) is justified by the provider decision in ADR 0004.
