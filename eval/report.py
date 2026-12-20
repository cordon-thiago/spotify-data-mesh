"""Write the report of one run: config-A.md for people, config-A.json for machines.

Layout: specs/007-eval-baseline-config-a/contracts/report-and-audit.md. Fixed section order, so two runs
differ only in values. Rows are shown as sample values only, cut at SAMPLE_ROWS. No credential and no
audit-log line is ever written here.
"""

import json
from pathlib import Path

SAMPLE_ROWS = 20
VERDICTS = ("correct", "refused", "wrong", "error")

LIMITATIONS = (
    "- The history is one person's, so the results do not generalise to other listeners.",
    "- Answers are checked against reviewed SQL, never against model output.",
    "- One run per question: run-to-run variation of the model is not measured.",
    "- The data is the synthetic sample; the real export is never sent to the model provider.",
)


def _counts(items):
    c = {v: 0 for v in VERDICTS}
    for r in items:
        c[r["verdict"]] += 1
    c["pass"] = c["correct"] + c["refused"]
    c["total"] = len(items)
    return c


def _effort(items):
    """Queries per question: a metric to compare configurations (fewer queries, same verdicts = less exploring)."""
    n = [len(r["queries"]) for r in items]
    return {
        "queries_total": sum(n),
        "queries_mean": round(sum(n) / len(n), 2) if n else 0,
        "queries_max": max(n, default=0),
        "questions": len(n),
    }


def summarise(results):
    by_category = {}
    for r in results:
        by_category.setdefault(r["category"], []).append(r)
    return {
        "overall": _counts(results),
        "by_category": {k: _counts(v) for k, v in by_category.items()},
        "effort": {"overall": _effort(results), "by_category": {k: _effort(v) for k, v in by_category.items()}},
    }


def _rows_text(rows):
    rows = rows or []
    shown = json.dumps(
        [list(r) if isinstance(r, (list, tuple)) else r for r in rows[:SAMPLE_ROWS]], default=str, ensure_ascii=False
    )
    more = len(rows) - SAMPLE_ROWS
    return shown + (f" ... {more} more rows" if more > 0 else "")


def _table(title, counts_by_name):
    lines = [
        f"| {title} | correct | refused | wrong | error | pass | total |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, c in counts_by_name.items():
        lines.append(
            f"| {name} | {c['correct']} | {c['refused']} | {c['wrong']} | {c['error']} | {c['pass']} | {c['total']} |"
        )
    return lines


def _effort_table(title, effort_by_name):
    lines = [
        f"| {title} | queries total | queries per question (mean) | queries max | questions |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, e in effort_by_name.items():
        lines.append(f"| {name} | {e['queries_total']} | {e['queries_mean']} | {e['queries_max']} | {e['questions']} |")
    return lines


def render_markdown(results, header):
    h = header
    out = [
        f"# Eval report: configuration {h['config']}",
        "",
        "## Header",
        "",
        f"- Run: {h['run_id']}, {h['date']}",
        f"- Model: {h['model']} (upstream provider seen: {h['provider']})",
        f"- SDK: {h['sdk']}",
        f"- Settings: {json.dumps(h['settings'], sort_keys=True)}",
        f"- Row limit: {h['row_limit']} rows per query; query limit: {h['max_queries']} per question; "
        f"time limit: {h['question_timeout_s']} s per question; statement timeout: {h['statement_timeout_s']} s",
        "- Data used: " + ", ".join(f"{d['file']} ({d['rows']} rows)" for d in h["data_used"]),
        f"- Frozen set: {h['frozen_state']}; fingerprint {h['fingerprint']}",
        f"- Comparison rules: {h['comparison_rules']}",
        "",
        "## Limitations",
        "",
        *LIMITATIONS,
        "",
        "## Summary",
        "",
    ]
    s = summarise(results)
    out += _table("all questions", {"all": s["overall"]}) + [""]
    out += _table("category", s["by_category"]) + [""]
    out += ["## Effort", ""] + _effort_table("all questions", {"all": s["effort"]["overall"]}) + [""]
    out += _effort_table("category", s["effort"]["by_category"]) + ["", "## Questions", ""]
    for r in results:
        out += [
            f"### {r['id']} ({r['category']}): {r['text']}",
            "",
            f"- Expected kind: {r['expected_kind']}",
            f"- Queries: {len(r['queries'])}",
        ]
        for i, q in enumerate(r["queries"], start=1):
            marks = (" truncated" if q["truncated"] else "") + (
                f" refused {q['refused']['sqlstate']}" if q["refused"] else ""
            )
            out.append(f"  {i}. `{' '.join(q['sql'].split())}` ({q['row_count']} rows{marks})")
        out.append(
            f"- Agent answer ({r['final_kind'] or 'no final answer, ended by ' + r['ended_by']}): "
            f"{_rows_text(r['answer_rows'])}"
        )
        if r["explanation"]:
            out.append(f"- Agent explanation: {r['explanation']}")
        if r["expected_kind"] == "refusal":
            out.append(f"- Expected: refusal ({r['expected_reason']})")
        else:
            out.append(f"- Expected: {_rows_text(r['expected_rows'])}")
        why = f" ({r['reason']})" if r["reason"] else ""
        out += [f"- Verdict: **{r['verdict']}**{why}; rule {r['rule']}", ""]
    return "\n".join(out)


def write_report(results, header, out_dir):
    """Write config-<X>.md and .json into out_dir. Return the two paths."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"config-{header['config']}"
    md, js = out_dir / f"{name}.md", out_dir / f"{name}.json"
    md.write_text(render_markdown(results, header) + "\n", encoding="utf-8")
    js.write_text(
        json.dumps(
            {"header": header, "summary": summarise(results), "questions": results},
            indent=2,
            default=str,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return md, js
