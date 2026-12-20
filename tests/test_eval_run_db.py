"""End to end tests of `run_config_a` on the real database with a scripted model (skipped without the database).

The eval directory is a temporary one with 12 trivial questions over marts.fct_listens. The throwaway row of the
sample-guard test is inserted by the owner in a transaction that is always rolled back.
"""

import json

import frozen_set
import psycopg
import pytest
import run as eval_run
import yaml
from fake_model import ScriptedModel
from settings import read_settings

from agent.connect import connect_agent, connect_dbt
from agent.model import ModelReply, ModelUnavailable, ToolCall

COUNT_SQL = "select count(*) from marts.fct_listens\n"


@pytest.fixture
def settings():
    s = read_settings()
    for key in ("POSTGRES_PASSWORD", "DBT_PASSWORD", "AGENT_PASSWORD"):
        if key not in s:
            pytest.skip(f"{key} not set")
    try:
        connect_dbt(s).close()
        connect_agent(s).close()
    except psycopg.Error:
        pytest.skip("database or roles not available (make up, make roles)")
    return {**s, "OPENROUTER_API_KEY": "sk-test-not-real", "EVAL_MODEL": "vendor/model"}


@pytest.fixture
def eval_dir(tmp_path):
    (tmp_path / "expected").mkdir()
    qs = []
    for n in range(1, 11):
        (tmp_path / "expected" / f"q{n:02d}.sql").write_text(COUNT_SQL)
        qs.append(
            {
                "id": f"q{n:02d}",
                "category": "basics",
                "text": f"Count the listens, variant {n}?",
                "expected": {"kind": "query"},
                "expected_sql": f"expected/q{n:02d}.sql",
            }
        )
    for n in (11, 12):
        qs.append(
            {
                "id": f"q{n}",
                "category": "out_of_scope",
                "text": f"Impossible question {n}?",
                "expected": {"kind": "refusal", "reason": "not in the data"},
            }
        )
    (tmp_path / "questions.yaml").write_text(yaml.safe_dump({"questions": qs}))
    frozen_set.write_lock(frozen_set.load_questions(tmp_path), tmp_path)
    return tmp_path


def expected_count(settings):
    conn = connect_dbt(settings)
    try:
        return conn.execute(COUNT_SQL).fetchone()[0]
    finally:
        conn.close()


def script(count):
    replies = []
    for _ in range(10):
        replies.append(ModelReply(tool_calls=[ToolCall("c", "run_sql", {"sql": COUNT_SQL})]))
        replies.append(ModelReply(tool_calls=[ToolCall("f", "final_answer", {"kind": "answer", "rows": [[count]]})]))
    for _ in range(2):
        replies.append(
            ModelReply(tool_calls=[ToolCall("f", "final_answer", {"kind": "cannot_answer", "explanation": "no"})])
        )
    return replies


def go(settings, eval_dir, tmp_path, count, **kw):
    model = ScriptedModel(script(count))
    code = eval_run.run_config_a(
        settings,
        eval_dir=eval_dir,
        out_dir=tmp_path / "out",
        audit_path=tmp_path / "audit.jsonl",
        make_model=lambda s: model,
        preflight_fn=lambda k, m: None,
        **kw,
    )
    return code, model


def test_full_run_writes_report_and_audit(settings, eval_dir, tmp_path, capsys):
    count = expected_count(settings)
    code, _ = go(settings, eval_dir, tmp_path, count)
    assert code == 0
    data = json.loads((tmp_path / "out" / "config-A.json").read_text())
    assert len(data["questions"]) == 12 and (tmp_path / "out" / "config-A.md").exists()
    assert data["summary"]["overall"] == {"correct": 10, "refused": 2, "wrong": 0, "error": 0, "pass": 12, "total": 12}
    lines = [json.loads(x) for x in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert sum(1 for x in lines if x.get("event") == "question_end") == 12
    assert str(count) not in json.dumps([x for x in lines if "rows" in x])
    # second run: same structure and fingerprint
    code, _ = go(settings, eval_dir, tmp_path, count)
    again = json.loads((tmp_path / "out" / "config-A.json").read_text())
    assert [q["id"] for q in again["questions"]] == [q["id"] for q in data["questions"]]
    assert again["header"]["fingerprint"] == data["header"]["fingerprint"]


def test_modified_question_stops_before_any_model_call(settings, eval_dir, tmp_path, capsys):
    qs = yaml.safe_load((eval_dir / "questions.yaml").read_text())
    qs["questions"][2]["text"] += " Please."
    (eval_dir / "questions.yaml").write_text(yaml.safe_dump(qs))
    code, model = go(settings, eval_dir, tmp_path, 1)
    assert code == 3 and model.calls == [] and not (tmp_path / "out").exists()
    assert "q03" in capsys.readouterr().out
    code, _ = go(settings, eval_dir, tmp_path, expected_count(settings), allow_modified=True)
    assert "MODIFIED: q03" in json.loads((tmp_path / "out" / "config-A.json").read_text())["header"]["frozen_state"]


def test_missing_lock_stops(settings, eval_dir, tmp_path):
    (eval_dir / "frozen.lock.json").unlink()
    code, model = go(settings, eval_dir, tmp_path, 1)
    assert code == 3 and model.calls == []


def test_sample_guard_on_the_same_connection(settings):
    """The throwaway row is uncommitted, so the guard must see it through the owner's own connection."""
    owner = psycopg.connect(
        host="127.0.0.1",
        port=settings.get("POSTGRES_PORT", "5432"),
        user=settings.get("POSTGRES_USER", "owner"),
        password=settings["POSTGRES_PASSWORD"],
        dbname=settings.get("POSTGRES_DB", "spotify_mesh"),
        autocommit=False,
    )
    try:
        ok, found = eval_run.check_sample(owner)
        owner.rollback()
        assert ok and found
        owner.execute("insert into raw.spotify_streams (source_file) values ('real_export_probe.json')")
        ok, found = eval_run.check_sample(owner)
        assert not ok and "real_export_probe.json" in [n for n, _ in found]
    finally:
        owner.rollback()
        owner.close()


def test_run_with_foreign_source_file_exits_4_without_model_call(settings, eval_dir, tmp_path, capsys):
    owner = psycopg.connect(
        host="127.0.0.1",
        port=settings.get("POSTGRES_PORT", "5432"),
        user=settings.get("POSTGRES_USER", "owner"),
        password=settings["POSTGRES_PASSWORD"],
        dbname=settings.get("POSTGRES_DB", "spotify_mesh"),
        autocommit=False,
    )
    try:
        owner.execute("insert into raw.spotify_streams (source_file) values ('real_export_probe.json')")

        class Boom:
            def complete(self, *a):
                raise AssertionError("the model must not be called")

        code = eval_run.run_config_a(
            settings,
            eval_dir=eval_dir,
            out_dir=tmp_path / "out",
            audit_path=tmp_path / "audit.jsonl",
            connect=lambda s: (owner, owner),
            make_model=lambda s: Boom(),
            preflight_fn=lambda k, m: None,
        )
        assert code == 4 and not (tmp_path / "out").exists()
        assert "real_export_probe.json" in capsys.readouterr().out
    finally:
        if not owner.closed:  # run_config_a closes the connections it was given; closing rolls back
            owner.rollback()
            owner.close()


@pytest.mark.parametrize("missing", ["OPENROUTER_API_KEY", "EVAL_MODEL"])
def test_missing_credential_exits_2_without_report(settings, eval_dir, tmp_path, missing, capsys):
    settings.pop(missing)
    code, model = go(settings, eval_dir, tmp_path, 1)
    out = capsys.readouterr().out
    assert code == 2 and missing in out and model.calls == [] and not (tmp_path / "out").exists()


def test_preflight_failure_exits_2_without_report(settings, eval_dir, tmp_path, capsys):
    def bad(key, model):
        raise ModelUnavailable("model not found on OpenRouter (check EVAL_MODEL)")

    model = ScriptedModel([])
    code = eval_run.run_config_a(
        settings,
        eval_dir=eval_dir,
        out_dir=tmp_path / "out",
        audit_path=tmp_path / "a.jsonl",
        make_model=lambda s: model,
        preflight_fn=bad,
    )
    assert code == 2 and not (tmp_path / "out").exists()


@pytest.mark.parametrize("config,phase", [("B", "6"), ("C", "7")])
def test_other_configurations_are_not_implemented(config, phase, capsys, monkeypatch):
    monkeypatch.setattr(eval_run, "read_settings", lambda: {"POSTGRES_PORT": "5432", "DBT_PASSWORD": "x"})
    assert eval_run.main(["--config", config]) == 2
    assert f"Phase {phase}" in capsys.readouterr().out
