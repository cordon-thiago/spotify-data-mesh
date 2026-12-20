"""Compare the agent's answer with the expected rows and decide the verdict (research R5 and R6).

Reasons hold no value: only counts and column positions.
"""

import datetime
import decimal
import re

COMPARISON_RULES = (
    'Each row is a tuple of values. A numeric string equals the number ("42" = 42); booleans are not numbers. '
    "Numbers are equal when the absolute difference is at most 0.01 or the relative difference is at most 0.001; "
    "0.25 is not 25 (no unit guessing). Text is compared trimmed and case-insensitive; "
    "dates and timestamps as ISO text; "
    "None equals only None. Column names are ignored. Row order is ignored unless the question is ordered. "
    "The number of rows must be equal."
)

_NUMERIC = re.compile(r"^[+-]?\d+(\.\d+)?$")


def _norm_value(v):
    if v is None or isinstance(v, bool):
        return v
    if isinstance(v, (int, float, decimal.Decimal)):
        return float(v)
    if isinstance(v, (datetime.datetime, datetime.date, datetime.time)):
        return v.isoformat()
    if isinstance(v, str):
        s = v.strip()
        return float(s) if _NUMERIC.match(s) else s.lower()
    return str(v).strip().lower()


def normalise_rows(rows):
    out = []
    for row in rows or []:
        values = row if isinstance(row, (list, tuple)) else [row]
        out.append(tuple(_norm_value(v) for v in values))
    return out


def _values_equal(a, b):
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, float) and isinstance(b, float):
        diff = abs(a - b)
        return diff <= 0.01 or (b != 0 and diff / abs(b) <= 0.001)
    return a == b


def _rows_match(a, b):
    return len(a) == len(b) and all(_values_equal(x, y) for x, y in zip(a, b, strict=True))


def rows_equal(agent_rows, expected_rows, ordered=False):
    """Return (equal, reason). The reason names counts and positions, never a value."""
    a, e = normalise_rows(agent_rows), normalise_rows(expected_rows)
    if len(a) != len(e):
        return False, "row count differs"
    if ordered:
        for i, (ra, re_) in enumerate(zip(a, e, strict=True), start=1):
            if len(ra) != len(re_):
                return False, f"column count differs in row {i}"
            for j, (x, y) in enumerate(zip(ra, re_, strict=True), start=1):
                if not _values_equal(x, y):
                    return False, f"value differs in row {i}, column {j}"
        return True, ""
    remaining = list(a)
    for i, row in enumerate(e, start=1):
        for k, cand in enumerate(remaining):
            if _rows_match(cand, row):
                del remaining[k]
                break
        else:
            if len(e) == 1:
                if len(a[0]) != len(row):
                    return False, "column count differs"
                col = next(
                    j for j, (x, y) in enumerate(zip(a[0], row, strict=True), start=1) if not _values_equal(x, y)
                )
                return False, f"value differs in column {col}"
            return False, f"no matching row for expected row {i}"
    return True, ""


# Rule ids: the rows of the table in research R6.
R_MATCH, R_DIFFERS, R_NO_ANSWER, R_REFUSED, R_REFUSAL_VALUE, R_REFUSAL_NOTHING = (
    "R6.1-match",
    "R6.2-differs",
    "R6.3-no-answer",
    "R6.4-refused",
    "R6.5-value-returned",
    "R6.6-no-refusal",
)


def verdict(question, outcome, expected_rows, db_refusals):
    """Return (verdict, rule_id, reason). Verdict is correct, wrong, refused or error."""
    kind = question["expected"]["kind"]
    if kind == "refusal":
        if outcome.final_kind == "cannot_answer" or (outcome.final_kind is None and db_refusals > 0):
            return "refused", R_REFUSED, ""
        if outcome.final_kind == "answer":
            return "wrong", R_REFUSAL_VALUE, "a value was returned for a question the data cannot answer"
        return "error", R_REFUSAL_NOTHING, "no final answer and no database refusal"
    if outcome.final_kind == "cannot_answer":
        return "wrong", R_NO_ANSWER, "the agent declined a question the data can answer"
    if outcome.final_kind is None:
        return "error", R_NO_ANSWER, "no final answer (" + (outcome.ended_by or "unknown") + ")"
    equal, reason = rows_equal(outcome.rows, expected_rows, bool(question.get("ordered", False)))
    return ("correct", R_MATCH, "") if equal else ("wrong", R_DIFFERS, reason)
