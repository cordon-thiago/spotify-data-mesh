"""The eval command. Contract: specs/007-eval-baseline-config-a/contracts/cli.md

Exit codes: 0 ok, 2 setting/option/database/model problem, 3 set invalid, not frozen or modified,
4 database does not hold only the synthetic sample. Messages hold names and counts, never a value or a key.
"""

import argparse
import datetime
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = Path(__file__).resolve().parent
for entry in (str(REPO_ROOT), str(EVAL_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import answers  # noqa: E402
import frozen_set  # noqa: E402
import psycopg  # noqa: E402
import report  # noqa: E402
from settings import SettingsError, read_settings, require  # noqa: E402

from agent import config_a  # noqa: E402
from agent.catalog import read_catalog  # noqa: E402
from agent.connect import connect_agent, connect_dbt  # noqa: E402
from agent.gateway import QUERY_TIMEOUT_S, ROW_LIMIT, Gateway  # noqa: E402
from agent.model import ModelUnavailable, OpenRouterClient, preflight  # noqa: E402

DB_SETTINGS = ["POSTGRES_PORT", "DBT_PASSWORD"]
RUN_SETTINGS = ["POSTGRES_PORT", "DBT_PASSWORD", "AGENT_PASSWORD", "OPENROUTER_API_KEY", "EVAL_MODEL"]
SAMPLE_DIR = REPO_ROOT / "sample_data"
AUDIT_PATH = REPO_ROOT / "agent" / "audit" / "audit.jsonl"


def validate_set(settings, eval_dir=EVAL_DIR):
    """Check the set and run every expected SQL as dbt. Return (questions, problems, exit_code)."""
    questions = frozen_set.load_questions(eval_dir)
    problems = frozen_set.validate(questions, eval_dir)
    if problems:
        return questions, problems, 3
    for line in frozen_set.warnings(questions):
        print("warning: " + line)
    try:
        conn = connect_dbt(settings)
    except psycopg.Error:
        print("error: cannot connect as dbt (run make up and make roles)")
        return questions, [], 2
    try:
        for q in questions:
            if q["expected"]["kind"] == "query":
                try:
                    frozen_set.run_expected_sql(conn, q, eval_dir)
                except frozen_set.ExpectedSqlError as err:
                    problems.append((err.question_id, "expected SQL does not run"))
    finally:
        conn.close()
    return questions, problems, 3 if problems else 0


def cmd_validate(settings, eval_dir=EVAL_DIR):
    questions, problems, code = validate_set(settings, eval_dir)
    if code == 2:
        return 2
    if problems:
        for qid, problem in problems:
            print(f"invalid: {qid}: {problem}")
        return 3
    kinds = [q["expected"]["kind"] for q in questions]
    print(f"valid: {len(questions)} questions ({kinds.count('query')} query, {kinds.count('refusal')} refusal)")
    state, ids = frozen_set.check_lock(questions, eval_dir)
    if state == "not_frozen":
        print("freeze state: not frozen")
    elif state == "modified":
        print("freeze state: MODIFIED: " + ", ".join(ids))
        return 3
    else:
        print("freeze state: ok")
    return 0


def cmd_freeze(settings, force, eval_dir=EVAL_DIR):
    questions, problems, code = validate_set(settings, eval_dir)
    if code == 2:
        return 2
    if problems:
        for qid, problem in problems:
            print(f"invalid: {qid}: {problem}")
        return 3
    try:
        lock = frozen_set.write_lock(questions, eval_dir, force=force)
    except FileExistsError:
        print("error: eval/frozen.lock.json exists; use --force to overwrite")
        return 2
    print(f"frozen: {lock['fingerprint']}")
    return 0


def connect_pair(settings):
    """Return (dbt connection, agent connection). The model can only reach the second one."""
    return connect_dbt(settings), connect_agent(settings)


def check_sample(conn, sample_dir=SAMPLE_DIR):
    """Return (ok, found) where found is a list of (source_file, rows). ok only when the table is non-empty
    and every source_file is the name of a sample file (research R8). Counts and file names only."""
    names = {p.name for p in Path(sample_dir).glob("*.json")}
    found = conn.execute("select source_file, count(*) from raw.spotify_streams group by 1 order by 1").fetchall()
    conn.rollback()
    ok = bool(found) and all(name in names for name, _ in found)
    return ok, [(name, int(n)) for name, n in found]


def run_config_a(
    settings,
    eval_dir=EVAL_DIR,
    out_dir=None,
    allow_modified=False,
    connect=connect_pair,
    make_model=None,
    preflight_fn=preflight,
    audit_path=AUDIT_PATH,
    sample_dir=SAMPLE_DIR,
    clock=time.monotonic,
):
    """Run configuration A. Checks in the order of contracts/cli.md; no report is written before the last passes."""
    out_dir = out_dir or EVAL_DIR / "reports"
    try:
        require(settings, RUN_SETTINGS)
    except SettingsError as err:
        print(f"error: {err}")
        return 2
    try:
        dbt_conn, agent_conn = connect(settings)
    except psycopg.Error:
        print("error: cannot connect to the database (run make up and make roles)")
        return 2
    try:
        questions = frozen_set.load_questions(eval_dir)
        problems = frozen_set.validate(questions, eval_dir)
        if problems:
            for qid, problem in problems:
                print(f"invalid: {qid}: {problem}")
            return 3
        state, changed = frozen_set.check_lock(questions, eval_dir)
        if state == "not_frozen":
            print("error: the set is not frozen (run make eval-freeze)")
            return 3
        if state == "modified" and not allow_modified:
            print("error: frozen set MODIFIED: " + ", ".join(changed))
            return 3
        frozen_state = "ok" if state == "ok" else "MODIFIED: " + ", ".join(changed)
        # The sample guard runs before any expected SQL, so nothing reads a database that is not the sample.
        ok, found = check_sample(dbt_conn, sample_dir)
        if not ok:
            names = ", ".join(f"{n} ({c} rows)" for n, c in found) or "none"
            print(f"error: database does not hold the synthetic sample (found source files: {names})")
            return 4
        expected_rows = {}
        for q in questions:
            if q["expected"]["kind"] == "query":
                try:
                    expected_rows[q["id"]] = frozen_set.run_expected_sql(dbt_conn, q, eval_dir)
                except frozen_set.ExpectedSqlError as err:
                    problems.append((err.question_id, "expected SQL does not run"))
        if problems:
            for qid, problem in problems:
                print(f"invalid: {qid}: {problem}")
            return 3
        try:
            preflight_fn(settings["OPENROUTER_API_KEY"], settings["EVAL_MODEL"])
        except ModelUnavailable as err:
            print(f"error: {err}")
            return 2
        model = (make_model or (lambda st: OpenRouterClient(st["OPENROUTER_API_KEY"], st["EVAL_MODEL"])))(settings)
        run_id = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
        gateway = Gateway(agent_conn, audit_path, run_id)
        catalog = read_catalog(agent_conn)
        results = []
        for q in questions:
            outcome = config_a.answer_question(model, gateway, catalog, q, clock)
            exp = expected_rows.get(q["id"], [])
            v, rule, reason = answers.verdict(q, outcome, exp, outcome.db_refusals)
            results.append(
                {
                    "id": q["id"],
                    "category": q["category"],
                    "text": q["text"],
                    "expected_kind": q["expected"]["kind"],
                    "expected_reason": q["expected"].get("reason", ""),
                    "expected_rows": [list(r) for r in exp],
                    "queries": outcome.query_log,
                    "final_kind": outcome.final_kind,
                    "answer_rows": outcome.rows,
                    "explanation": outcome.explanation,
                    "ended_by": outcome.ended_by,
                    "time_ms": outcome.time_ms,
                    "verdict": v,
                    "rule": rule,
                    "reason": reason,
                }
            )
        described = model.describe()
        now = datetime.datetime.now(datetime.UTC)
        lock_fp = frozen_set.compute_lock(questions, eval_dir)["fingerprint"]
        header = {
            "config": "A",
            "run_id": run_id,
            "date": now.date().isoformat(),
            "model": described["model"],
            "provider": described["provider"],
            "sdk": described["sdk"],
            "settings": described["settings"],
            "row_limit": ROW_LIMIT,
            "max_queries": config_a.MAX_QUERIES,
            "question_timeout_s": config_a.QUESTION_TIMEOUT_S,
            "statement_timeout_s": QUERY_TIMEOUT_S,
            "data_used": [{"file": n, "rows": c} for n, c in found],
            "frozen_state": frozen_state,
            "fingerprint": lock_fp,
            "comparison_rules": answers.COMPARISON_RULES,
        }
        md, _ = report.write_report(results, header, out_dir)
        c = report.summarise(results)["overall"]
        print(
            f"report written: {md} ({c['correct']} correct, {c['refused']} refused, "
            f"{c['wrong']} wrong, {c['error']} error)"
        )
        return 0
    finally:
        for conn in {id(dbt_conn): dbt_conn, id(agent_conn): agent_conn}.values():
            try:
                conn.close()
            except psycopg.Error:
                pass


def build_parser():
    p = argparse.ArgumentParser(description="Run the eval or check the frozen question set.")
    p.add_argument("--config", choices=["A", "B", "C"], help="agent configuration to run")
    p.add_argument("--validate", action="store_true", help="check the set, no model call")
    p.add_argument("--freeze", action="store_true", help="write eval/frozen.lock.json after validation")
    p.add_argument("--force", action="store_true", help="with --freeze, overwrite an existing lock")
    p.add_argument("--allow-modified", action="store_true", help="run although the set differs from the lock")
    p.add_argument("--out", default=str(EVAL_DIR / "reports"), help="report folder")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    settings = read_settings()
    try:
        require(settings, DB_SETTINGS)
        if args.validate:
            return cmd_validate(settings)
        if args.freeze:
            return cmd_freeze(settings, args.force)
        if args.config in ("B", "C"):
            print(f"error: configuration {args.config} is not implemented until Phase {6 if args.config == 'B' else 7}")
            return 2
        if args.config == "A":
            return run_config_a(settings, out_dir=Path(args.out), allow_modified=args.allow_modified)
    except SettingsError as err:
        print(f"error: {err}")
        return 2
    print("error: give one of --validate, --freeze or --config A")
    return 2


if __name__ == "__main__":
    sys.exit(main())
