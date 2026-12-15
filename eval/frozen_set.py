"""The frozen question set: load, validate, freeze with a hash lock, detect change.

Formats: specs/007-eval-baseline-config-a/contracts/eval-files.md
"""

import datetime
import hashlib
import json
import re
from pathlib import Path

import psycopg
import yaml

QUESTIONS_FILE = "questions.yaml"
LOCK_FILE = "frozen.lock.json"
EXPECTED_DIR = "expected"

# Constraints of the set (quoted from the contract):
#   "exactly 12 questions", "id unique", "`expected.kind` is `query` or `refusal`"
QUESTION_COUNT = 12
KINDS = ("query", "refusal")
ID_PATTERN = re.compile(r"^q\d{2}$")
RELATIVE_DATES = [
    "today",
    "yesterday",
    "last year",
    "last month",
    "last week",
    "this year",
    "this month",
    "this week",
    "recently",
]
RELATIVE_RE = re.compile(r"\b(" + "|".join(re.escape(p) for p in RELATIVE_DATES) + r")\b", re.IGNORECASE)
TRAP_CATEGORIES = {"timezone", "podcasts", "nulls", "completed_listens", "distinct_counts"}


class ExpectedSqlError(Exception):
    """An expected SQL failed. Names the question only, never the database message."""

    def __init__(self, question_id):
        super().__init__(f"expected SQL failed for {question_id}")
        self.question_id = question_id


def load_questions(eval_dir):
    data = yaml.safe_load((Path(eval_dir) / QUESTIONS_FILE).read_text(encoding="utf-8"))
    return list((data or {}).get("questions") or [])


def _expected_path(question, eval_dir):
    """Resolved SQL path, or None when it is missing or outside eval/expected/."""
    rel = question.get("expected_sql")
    if not rel:
        return None
    path = (Path(eval_dir) / rel).resolve()
    if not path.is_relative_to((Path(eval_dir) / EXPECTED_DIR).resolve()):
        return None
    return path


def validate(questions, eval_dir):
    """Return a list of (question id, problem). Empty means valid."""
    problems = []
    if len(questions) != QUESTION_COUNT:
        problems.append(("set", f"expected exactly {QUESTION_COUNT} questions, found {len(questions)}"))
    seen = set()
    for q in questions:
        qid = q.get("id")
        label = qid if isinstance(qid, str) else "set"
        if not isinstance(qid, str) or not ID_PATTERN.match(qid):
            problems.append((label, "malformed id (expected qNN)"))
        elif qid in seen:
            problems.append((qid, "duplicate id"))
        else:
            seen.add(qid)
        if not q.get("category"):
            problems.append((label, "missing category"))
        text = q.get("text")
        if not text:
            problems.append((label, "missing text"))
        elif RELATIVE_RE.search(text):
            problems.append((label, "text uses a relative date"))
        expected = q.get("expected")
        kind = expected.get("kind") if isinstance(expected, dict) else None
        if kind not in KINDS:
            problems.append((label, "unknown expected.kind (query or refusal)"))
        elif kind == "query":
            if not q.get("expected_sql"):
                problems.append((label, "query without expected_sql"))
            elif _expected_path(q, eval_dir) is None:
                problems.append((label, "expected_sql outside eval/expected/"))
            elif not _expected_path(q, eval_dir).is_file():
                problems.append((label, "expected_sql file is missing"))
        elif not expected.get("reason"):
            problems.append((label, "refusal without reason"))
    if not any((q.get("expected") or {}).get("kind") == "refusal" for q in questions):
        problems.append(("set", "no question with expected.kind refusal"))
    return problems


def warnings(questions):
    if not any(q.get("category") in TRAP_CATEGORIES for q in questions):
        return ["no trap category present (" + ", ".join(sorted(TRAP_CATEGORIES)) + ")"]
    return []


def canonical_record(question):
    record = {
        "id": question.get("id"),
        "category": question.get("category"),
        "text": question.get("text"),
        "expected": question.get("expected"),
        "ordered": bool(question.get("ordered", False)),
    }
    return json.dumps(record, sort_keys=True, ensure_ascii=False, default=str)


def _sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


def compute_lock(questions, eval_dir):
    entries = []
    for q in questions:
        entry = {"id": q["id"], "record_hash": _sha(canonical_record(q))}
        if (q.get("expected") or {}).get("kind") == "query":
            entry["sql_hash"] = _sha(_expected_path(q, eval_dir).read_bytes())
        entries.append(entry)
    return {"fingerprint": _fingerprint(entries), "questions": entries}


def _fingerprint(entries):
    parts = sorted(e["record_hash"] + e.get("sql_hash", "") for e in entries)
    return _sha("".join(parts))


def write_lock(questions, eval_dir, force=False):
    path = Path(eval_dir) / LOCK_FILE
    if path.exists() and not force:
        raise FileExistsError("lock exists; use --force to overwrite")
    lock = compute_lock(questions, eval_dir)
    lock["frozen_at"] = datetime.date.today().isoformat()
    path.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    return lock


def check_lock(questions, eval_dir):
    """Return ("ok" | "not_frozen" | "modified", ids)."""
    path = Path(eval_dir) / LOCK_FILE
    if not path.exists():
        return "not_frozen", []
    saved = {e["id"]: e for e in json.loads(path.read_text(encoding="utf-8"))["questions"]}
    now = {e["id"]: e for e in compute_lock(questions, eval_dir)["questions"]}
    changed = sorted(i for i in set(saved) | set(now) if saved.get(i) != now.get(i))
    return ("modified", changed) if changed else ("ok", [])


def run_expected_sql(conn, question, eval_dir):
    """Run the question's SQL in a read-only transaction that is rolled back; return the rows."""
    sql = _expected_path(question, eval_dir).read_text(encoding="utf-8")
    try:
        conn.execute("set transaction read only")
        rows = conn.execute(sql).fetchall()
    except psycopg.Error:
        raise ExpectedSqlError(question["id"]) from None
    finally:
        conn.rollback()
    return rows
