# Contract: report and audit log

## Report (`eval/reports/config-A.md`)

Fixed section order, so two runs differ only in values:

1. **Header**: configuration, run id and date, model id, SDK version, settings (`max_tokens`, sampling defaults), row limit, query and time limits, data used (source files and row counts), frozen-set state and fingerprint, the comparison rules of research R5.
2. **Limitations**: single user's history, so results do not generalise; answers checked against reviewed SQL, never against model output; one run per question, so run-to-run variation is not measured; synthetic sample data.
3. **Summary**: a table of verdict counts (correct, refused, wrong, error, pass total) and a table per category with the same columns.
4. **Effort**: queries per question, overall and per category (total, mean, max). It is a comparison metric between configurations: the same verdicts with fewer queries mean less exploring. The query limit stays at 8 so runs remain comparable.
5. **Questions**: one block per question in file order: id, category, text, expected kind; each generated query with row count, `truncated` and `refused` marks; agent answer (rows) and agent explanation; expected answer (rows, or "refusal: reason"); verdict and rule.

`eval/reports/config-A.json` holds the same data for machines (used by the tests to check structure and by Phase 6 to compute deltas). No credential, no audit-log line and no real value appears in either file; the answers hold sample values only, which is why the sample guard runs first.

## Audit line (`agent/audit/audit.jsonl`)

```json
{"run_id": "20261211T101500Z", "question_id": "q01", "question": "How many listens are in my history?", "seq": 1, "query": "select count(*) from marts.fct_listens",
 "rows_returned": 1, "truncated": false, "refused": null, "elapsed_ms": 12}
{"run_id": "...", "question_id": "q01", "event": "question_end", "final_kind": "answer", "queries": 1}
```

`question` is the question text as the agent received it, repeated on every line so each line stands alone (constitution I: question, generated query, row count). `refused` is null or `{"sqlstate": "42501", "kind": "insufficient_privilege"}`. The generated query text is kept (the constitution requires it); result rows are never written. A test runs a query that selects real values and asserts that none of them appears in the file.
