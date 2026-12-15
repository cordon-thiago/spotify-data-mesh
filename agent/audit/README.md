# Audit log

`make eval` writes the local audit log here, `audit.jsonl`: one JSON line per query the agent sends to the database, plus one per question end. A line holds the question, the SQL text, the row count and the flags, never a row value. The `*.jsonl` files are ignored by git and are never committed.
