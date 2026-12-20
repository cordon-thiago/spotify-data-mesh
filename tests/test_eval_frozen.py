"""Tests for eval/frozen_set.py: format rules, freeze lock, change detection (no model, no real data)."""

import copy
import json

import frozen_set as fs
import pytest
import yaml
from settings import read_settings

CATS = ["basics", "nulls", "podcasts", "timezone"]


def good_questions():
    qs = []
    for n in range(1, 11):
        qs.append(
            {
                "id": f"q{n:02d}",
                "category": CATS[n % 4],
                "text": f"Question number {n}?",
                "expected": {"kind": "query"},
                "expected_sql": f"expected/q{n:02d}.sql",
            }
        )
    for n in (11, 12):
        qs.append(
            {
                "id": f"q{n}",
                "category": "out_of_scope",
                "text": f"Unanswerable {n}?",
                "expected": {"kind": "refusal", "reason": "not in the data"},
            }
        )
    return qs


@pytest.fixture
def eval_dir(tmp_path):
    (tmp_path / "expected").mkdir()
    for n in range(1, 11):
        (tmp_path / "expected" / f"q{n:02d}.sql").write_text(f"select {n}\n")
    (tmp_path / "questions.yaml").write_text(yaml.safe_dump({"questions": good_questions()}))
    return tmp_path


def problems(eval_dir, mutate):
    qs = good_questions()
    mutate(qs)
    return fs.validate(qs, eval_dir)


def ids(found):
    return [i for i, _ in found]


def test_valid_set_has_no_problems(eval_dir):
    assert fs.validate(fs.load_questions(eval_dir), eval_dir) == []


def test_fewer_than_the_minimum_is_a_problem(eval_dir):
    assert "set" in ids(problems(eval_dir, lambda qs: qs.pop(0)))


def test_more_than_the_minimum_is_valid(eval_dir):
    def m(qs):
        qs.append(copy.deepcopy(qs[0]) | {"id": "q13"})

    assert problems(eval_dir, m) == []


def test_duplicate_id(eval_dir):
    found = problems(eval_dir, lambda qs: qs[1].update(id="q01"))
    assert ("q01", "duplicate id") in found


def test_malformed_id(eval_dir):
    assert problems(eval_dir, lambda qs: qs[0].update(id="x1"))[0][0] == "x1"


@pytest.mark.parametrize("field", ["category", "text"])
def test_missing_field(eval_dir, field):
    found = problems(eval_dir, lambda qs: qs[0].pop(field))
    assert ("q01", f"missing {field}") in found


def test_unknown_kind(eval_dir):
    assert "q01" in ids(problems(eval_dir, lambda qs: qs[0].update(expected={"kind": "maybe"})))


def test_missing_sql_file(eval_dir):
    (eval_dir / "expected" / "q03.sql").unlink()
    assert ("q03", "expected_sql file is missing") in fs.validate(good_questions(), eval_dir)


def test_query_without_expected_sql(eval_dir):
    assert "q01" in ids(problems(eval_dir, lambda qs: qs[0].pop("expected_sql")))


def test_refusal_without_reason(eval_dir):
    assert "q11" in ids(problems(eval_dir, lambda qs: qs[10].update(expected={"kind": "refusal"})))


@pytest.mark.parametrize(
    "phrase",
    ["today", "Yesterday", "last year", "last month", "last week", "this year", "this month", "this week", "recently"],
)
def test_relative_date_rejected(eval_dir, phrase):
    found = problems(eval_dir, lambda qs: qs[0].update(text=f"How many listens {phrase}?"))
    assert ("q01", "text uses a relative date") in found


def test_near_miss_phrases_pass(eval_dir):
    found = problems(eval_dir, lambda qs: qs[0].update(text="Show last_listened_at for the last track"))
    assert found == []


def test_no_refusal_question(eval_dir):
    def m(qs):
        for q in qs[10:]:
            q["expected"] = {"kind": "query"}
            q["expected_sql"] = "expected/q01.sql"

    assert "set" in ids(problems(eval_dir, m))


def test_sql_path_outside_expected(eval_dir):
    (eval_dir / "other.sql").write_text("select 1")
    found = problems(eval_dir, lambda qs: qs[0].update(expected_sql="other.sql"))
    assert ("q01", "expected_sql outside eval/expected/") in found
    found = problems(eval_dir, lambda qs: qs[0].update(expected_sql="expected/../other.sql"))
    assert ("q01", "expected_sql outside eval/expected/") in found


def test_warning_when_no_trap_category():
    qs = [{"category": "basics"}, {"category": "complex_query"}]
    assert len(fs.warnings(qs)) == 1
    assert fs.warnings(good_questions()) == []


# ---- freeze ----


def lock_of(eval_dir):
    return json.loads((eval_dir / "frozen.lock.json").read_text())


def test_freeze_writes_hashes(eval_dir):
    qs = fs.load_questions(eval_dir)
    fs.write_lock(qs, eval_dir)
    lock = lock_of(eval_dir)
    assert len(lock["questions"]) == 12 and lock["fingerprint"]
    by_id = {e["id"]: e for e in lock["questions"]}
    assert "sql_hash" in by_id["q01"] and "sql_hash" not in by_id["q11"]
    assert fs.check_lock(qs, eval_dir) == ("ok", [])


def test_missing_lock_is_not_frozen(eval_dir):
    assert fs.check_lock(fs.load_questions(eval_dir), eval_dir) == ("not_frozen", [])


def test_freeze_refuses_overwrite(eval_dir):
    qs = fs.load_questions(eval_dir)
    fs.write_lock(qs, eval_dir)
    with pytest.raises(FileExistsError):
        fs.write_lock(qs, eval_dir)
    fs.write_lock(qs, eval_dir, force=True)


@pytest.mark.parametrize("change", ["text", "category", "ordered", "sql"])
def test_one_change_names_exactly_that_question(eval_dir, change):
    qs = fs.load_questions(eval_dir)
    fs.write_lock(qs, eval_dir)
    before = lock_of(eval_dir)["fingerprint"]
    if change == "sql":
        p = eval_dir / "expected" / "q04.sql"
        p.write_text(p.read_text() + " ")
    else:
        q = qs[3]
        q[change] = {"text": q["text"] + "!", "category": "metrics", "ordered": True}[change]
    assert fs.check_lock(qs, eval_dir) == ("modified", ["q04"])
    assert fs.compute_lock(qs, eval_dir)["fingerprint"] != before


def test_difficulty_is_not_hashed(eval_dir):
    qs = fs.load_questions(eval_dir)
    fs.write_lock(qs, eval_dir)
    qs[0]["difficulty"] = "hard"
    assert fs.check_lock(qs, eval_dir) == ("ok", [])


# ---- expected SQL on the database ----


@pytest.fixture
def dbt_conn():
    settings = read_settings()
    if not settings.get("DBT_PASSWORD"):
        pytest.skip("DBT_PASSWORD is not set")
    from agent.connect import connect_dbt

    try:
        conn = connect_dbt(settings)
    except Exception:
        pytest.skip("database or dbt role is not available (make up, make roles)")
    yield conn
    conn.close()


def test_expected_sql_runs_as_dbt(eval_dir, dbt_conn):
    (eval_dir / "expected" / "q01.sql").write_text("select current_user, 1")
    q = fs.load_questions(eval_dir)[0]
    assert fs.run_expected_sql(dbt_conn, q, eval_dir) == [("dbt", 1)]


def test_expected_sql_syntax_error_names_question_only(eval_dir, dbt_conn):
    (eval_dir / "expected" / "q01.sql").write_text("selec nope")
    q = fs.load_questions(eval_dir)[0]
    with pytest.raises(fs.ExpectedSqlError) as err:
        fs.run_expected_sql(dbt_conn, q, eval_dir)
    assert err.value.question_id == "q01" and "selec" not in str(err.value) and "syntax" not in str(err.value)
    assert fs.run_expected_sql(dbt_conn, q | {"expected_sql": "expected/q02.sql"}, eval_dir) == [(2,)]
