# Contract: eval files

## `eval/questions.yaml`

Top-level key `questions`, a list of 12 entries with the fields of [data-model.md](../data-model.md). The draft already in the repository follows this format; the owner edits wording and categories before the freeze. A leading comment states the freeze rule. Validation fails on: not exactly 12 entries, no question with `expected.kind: refusal` (FR-003: at least one question the data cannot answer), duplicate or malformed id, missing category or text, unknown `expected.kind`, `query` without an existing `expected_sql`, `refusal` without `reason`, a text containing a relative-date phrase (`today`, `yesterday`, `last year`, `last month`, `last week`, `this year`, `this month`, `this week`, `recently`), matched as whole phrases, case-insensitive, an `expected_sql` path outside `eval/expected/`. Validation only warns (exit 0, one line) when none of the trap categories `timezone`, `podcasts`, `nulls`, `completed_listens`, `distinct_counts` appears, so FR-003 is checked without taking the choice of questions from the owner.

## `eval/expected/qNN.sql`

One SQL statement per file, owner-written and reviewed. It runs as the `dbt` role on the database the agent sees and returns the rows of the expected answer (a scalar is one row, one column). It must be deterministic: an `order by` where the question has `ordered: true`, and no use of `now()` or `current_date`. Column names are free; only values are compared.

## `eval/frozen.lock.json`

```json
{
  "fingerprint": "<sha256 hex>",
  "frozen_at": "2026-12-xx",
  "questions": [
    {"id": "q01", "record_hash": "<sha256>", "sql_hash": "<sha256>"},
    {"id": "q11", "record_hash": "<sha256>"}
  ]
}
```

Committed. Written only by `--freeze`. A change to any hashed input is reported by id.
