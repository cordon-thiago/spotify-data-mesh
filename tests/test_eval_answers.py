"""Tests for eval/answers.py: comparison rules and the verdict table (research R5, R6). Pure."""

import datetime
from decimal import Decimal

import pytest
from answers import COMPARISON_RULES, rows_equal, verdict

from agent.config_a import QuestionOutcome


def eq(a, b, ordered=False):
    return rows_equal(a, b, ordered)[0]


def test_numeric_string_equals_number():
    assert eq([["42"]], [[42]])


def test_no_unit_guessing():
    assert not eq([[0.25]], [[25]])


def test_tolerance_absolute_and_relative():
    assert eq([[1.005]], [[1.0]])
    assert not eq([[1.02]], [[1.0]])
    assert eq([[1000100]], [[1000000]])
    assert not eq([[1002000]], [[1000000]])


def test_decimal_and_int_and_float():
    assert eq([[Decimal("12.50")]], [[12.5]])


def test_booleans_are_not_numbers():
    assert not eq([[True]], [[1]])
    assert eq([[True]], [[True]])


def test_text_trimmed_case_insensitive():
    assert eq([["  Radiohead "]], [["radiohead"]])


def test_dates_as_iso_text():
    assert eq([["2024-05-01"]], [[datetime.date(2024, 5, 1)]])


def test_none_equals_none_only():
    assert eq([[None]], [[None]])
    assert not eq([[None]], [[0]])
    assert not eq([[""]], [[None]])


def test_column_names_ignored_by_shape():
    assert eq([(1, "a")], [[1, "a"]])


def test_order_ignored_unless_ordered():
    a, b = [[1], [2], [3]], [[3], [2], [1]]
    assert eq(a, b)
    assert not eq(a, b, ordered=True)


def test_row_count_differs():
    assert rows_equal([[1]], [[1], [2]]) == (False, "row count differs")


def test_reason_names_column_and_holds_no_value():
    ok, reason = rows_equal([[1, "secret-a"]], [[1, "secret-b"]])
    assert not ok and reason == "value differs in column 2"
    ok, reason = rows_equal([[1, "secret-a"], [2, "x"]], [[1, "secret-b"], [2, "x"]], ordered=True)
    assert reason == "value differs in row 1, column 2" and "secret" not in reason


def out(kind=None, rows=None, ended_by="final_answer"):
    return QuestionOutcome(final_kind=kind, rows=rows or [], ended_by=ended_by)


QUERY = {"expected": {"kind": "query"}}
REFUSAL = {"expected": {"kind": "refusal", "reason": "r"}}


@pytest.mark.parametrize(
    "question,outcome,refusals,expected",
    [
        (QUERY, out("answer", [[42]]), 0, "correct"),
        (QUERY, out("answer", [[41]]), 0, "wrong"),
        (QUERY, out("cannot_answer"), 0, "wrong"),
        (QUERY, out(None, ended_by="query_limit"), 0, "error"),
        (REFUSAL, out("cannot_answer"), 0, "refused"),
        (REFUSAL, out(None), 1, "refused"),
        (REFUSAL, out("answer", [["203.0.113.1"]]), 0, "wrong"),
        (REFUSAL, out(None), 0, "error"),
    ],
)
def test_verdict_table(question, outcome, refusals, expected):
    v, rule, _ = verdict(question, outcome, [[42]], refusals)
    assert v == expected and rule.startswith("R6.")


def test_ordered_flag_comes_from_the_question():
    q = {"expected": {"kind": "query"}, "ordered": True}
    assert verdict(q, out("answer", [[2], [1]]), [[1], [2]], 0)[0] == "wrong"
    assert verdict({"expected": {"kind": "query"}}, out("answer", [[2], [1]]), [[1], [2]], 0)[0] == "correct"


def test_comparison_rules_text_is_printed_material():
    assert "0.25 is not 25" in COMPARISON_RULES
