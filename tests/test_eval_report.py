"""Tests for eval/report.py on prepared results (pure)."""

import json
import re

from answers import COMPARISON_RULES
from report import SAMPLE_ROWS, summarise, write_report

VERDICT_PLAN = ["correct"] * 5 + ["refused"] * 1 + ["wrong"] * 4 + ["error"] * 2
CATEGORIES = ["basics", "nulls", "timezone"]


def make_results():
    out = []
    for i, v in enumerate(VERDICT_PLAN, start=1):
        refusal = v == "refused"
        out.append(
            {
                "id": f"q{i:02d}",
                "category": CATEGORIES[i % 3],
                "text": f"Question {i}?",
                "expected_kind": "refusal" if refusal else "query",
                "expected_reason": "not in the data" if refusal else "",
                "expected_rows": [] if refusal else [[i]],
                "queries": [
                    {
                        "sql": "select\n  1",
                        "row_count": 1,
                        "truncated": i == 2,
                        "refused": {"sqlstate": "42501", "kind": "insufficient_privilege"} if i == 3 else None,
                    }
                ],
                "final_kind": None if v == "error" else "answer",
                "answer_rows": [[i]],
                "explanation": "because",
                "ended_by": "query_limit" if v == "error" else "final_answer",
                "time_ms": 10,
                "verdict": v,
                "rule": "R6.x",
                "reason": "row count differs" if v == "wrong" else "",
            }
        )
    return out


def make_header(**kw):
    h = {
        "config": "A",
        "run_id": "20261211T101500Z",
        "date": "2026-12-11",
        "model": "vendor/model",
        "provider": "UpstreamCo",
        "sdk": "openai 3.68.0",
        "settings": {"temperature": 0, "max_tokens": 1024},
        "row_limit": 100,
        "max_queries": 8,
        "question_timeout_s": 120,
        "statement_timeout_s": 15,
        "data_used": [{"file": "streaming_history_audio_sample.json", "rows": 1767}],
        "frozen_state": "ok",
        "fingerprint": "abc123",
        "comparison_rules": COMPARISON_RULES,
    }
    h.update(kw)
    return h


def test_summary_counts():
    s = summarise(make_results())
    assert s["overall"] == {"correct": 5, "refused": 1, "wrong": 4, "error": 2, "pass": 6, "total": 12}
    assert sum(c["total"] for c in s["by_category"].values()) == 12
    assert sum(c["pass"] for c in s["by_category"].values()) == 6


def test_effort_counts_queries_per_question():
    results = make_results()
    n = [len(r["queries"]) for r in results]
    e = summarise(results)["effort"]
    assert e["overall"] == {
        "queries_total": sum(n),
        "queries_mean": round(sum(n) / len(n), 2),
        "queries_max": max(n),
        "questions": len(n),
    }
    assert sum(c["queries_total"] for c in e["by_category"].values()) == sum(n)


def test_markdown_sections_in_fixed_order(tmp_path):
    md, _ = write_report(make_results(), make_header(), tmp_path)
    text = md.read_text()
    positions = [text.index(f"## {s}") for s in ("Header", "Limitations", "Summary", "Effort", "Questions")]
    assert positions == sorted(positions)


def test_header_and_limitations_content(tmp_path):
    md, _ = write_report(make_results(), make_header(), tmp_path)
    text = md.read_text()
    for needle in (
        "vendor/model",
        "UpstreamCo",
        "openai 3.68.0",
        "100 rows per query",
        "8 per question",
        "120 s",
        "streaming_history_audio_sample.json (1767 rows)",
        "fingerprint abc123",
        COMPARISON_RULES,
        "one person's",
        "reviewed SQL",
    ):
        assert needle in text


def test_two_reports_differ_only_in_the_run_line(tmp_path):
    a, _ = write_report(make_results(), make_header(), tmp_path / "a")
    b, _ = write_report(make_results(), make_header(run_id="20270101T000000Z", date="2027-01-01"), tmp_path / "b")
    diff = [(x, y) for x, y in zip(a.read_text().splitlines(), b.read_text().splitlines(), strict=True) if x != y]
    assert len(diff) == 1 and diff[0][0].startswith("- Run:")


def test_json_twin_has_same_counts(tmp_path):
    _, js = write_report(make_results(), make_header(), tmp_path)
    data = json.loads(js.read_text())
    assert data["summary"]["overall"]["pass"] == 6 and len(data["questions"]) == 12


def test_long_answers_are_cut(tmp_path):
    r = make_results()
    r[0]["answer_rows"] = [[n] for n in range(SAMPLE_ROWS + 5)]
    md, _ = write_report(r, make_header(), tmp_path)
    assert "5 more rows" in md.read_text()


def test_no_key_shaped_text(tmp_path):
    md, js = write_report(make_results(), make_header(), tmp_path)
    for p in (md, js):
        assert not re.search(r"sk-[A-Za-z0-9]", p.read_text())


def test_query_marks_and_verdict_lines(tmp_path):
    text = write_report(make_results(), make_header(), tmp_path)[0].read_text()
    assert "truncated" in text and "refused 42501" in text and "**wrong** (row count differs)" in text
    assert "ended by query_limit" in text and "Expected: refusal (not in the data)" in text
