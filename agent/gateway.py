"""The only path from the model to the database (research R2, R3; contracts/report-and-audit.md).

The connection is the `agent` role (agent/connect.py). On top of its grants, every query runs in a
read-only transaction with a statement timeout, through a server-side cursor that returns at most
ROW_LIMIT rows, and is always rolled back. One audit line per query; no row value is ever written.
Database error text is never returned or logged, because it can echo values.
"""

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import psycopg
from psycopg import errors

ROW_LIMIT = 100
QUERY_TIMEOUT_S = 15


@dataclass
class QueryResult:
    rows: list = field(default_factory=list)
    columns: list = field(default_factory=list)
    row_count: int = 0
    truncated: bool = False
    refused: dict | None = None  # {"sqlstate": ..., "kind": ...}
    error_kind: str | None = None  # exception class name only
    elapsed_ms: int = 0


class Gateway:
    def __init__(self, conn, audit_path, run_id, row_limit=ROW_LIMIT, query_timeout_s=QUERY_TIMEOUT_S):
        self.conn = conn
        self.audit_path = Path(audit_path)
        self.run_id = run_id
        self.row_limit = row_limit
        self.query_timeout_s = query_timeout_s

    def execute(self, question_id, question, seq, sql):
        started = time.monotonic()
        result = QueryResult()
        try:
            self.conn.execute("set transaction read only")
            self.conn.execute(f"set local statement_timeout = '{int(self.query_timeout_s)}s'")
            with self.conn.cursor(name="eval_cursor") as cur:
                cur.execute(sql)
                result.columns = [c.name for c in (cur.description or [])]
                fetched = cur.fetchmany(self.row_limit + 1)
            result.truncated = len(fetched) > self.row_limit
            result.rows = [list(r) for r in fetched[: self.row_limit]]
            result.row_count = len(result.rows)
        except errors.InsufficientPrivilege as exc:
            result.refused = {"sqlstate": exc.sqlstate, "kind": "insufficient_privilege"}
        except errors.ReadOnlySqlTransaction as exc:
            result.refused = {"sqlstate": exc.sqlstate, "kind": "read_only"}
        except errors.QueryCanceled as exc:
            result.refused = {"sqlstate": exc.sqlstate, "kind": "timeout"}
        except psycopg.Error as exc:
            result.error_kind = type(exc).__name__
        finally:
            try:
                self.conn.rollback()
            except psycopg.Error:
                pass
        result.elapsed_ms = int((time.monotonic() - started) * 1000)
        self._audit(
            {
                "run_id": self.run_id,
                "question_id": question_id,
                "question": question,
                "seq": seq,
                "query": sql,
                "rows_returned": result.row_count,
                "truncated": result.truncated,
                "refused": result.refused,
                "elapsed_ms": result.elapsed_ms,
            }
        )
        return result

    def log_question_end(self, question_id, final_kind, queries):
        self._audit(
            {
                "run_id": self.run_id,
                "question_id": question_id,
                "event": "question_end",
                "final_kind": final_kind,
                "queries": queries,
            }
        )

    def _audit(self, entry):
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        with self.audit_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=True) + "\n")
