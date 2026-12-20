"""Gateway and catalog tests with the real agent role (skipped when the database or roles are missing)."""

import json
import uuid

import pytest
from settings import read_settings

from agent.catalog import read_catalog
from agent.connect import connect_agent
from agent.gateway import ROW_LIMIT, Gateway


@pytest.fixture
def conn():
    settings = read_settings()
    if not settings.get("AGENT_PASSWORD"):
        pytest.skip("AGENT_PASSWORD is not set")
    try:
        c = connect_agent(settings)
    except Exception:
        pytest.skip("database or agent role is not available (make up, make roles)")
    yield c
    c.close()


@pytest.fixture
def gateway(conn, tmp_path):
    return Gateway(conn, tmp_path / "audit.jsonl", run_id="t" + uuid.uuid4().hex[:6])


def run(gateway, sql, seq=1):
    return gateway.execute("q01", "A test question?", seq, sql)


def audit_lines(gateway):
    return [json.loads(x) for x in gateway.audit_path.read_text().splitlines()]


@pytest.mark.parametrize("sql", ["select * from raw.spotify_streams", "select * from staging.stg_spotify__streams"])
def test_raw_and_staging_are_refused_by_the_database(gateway, sql):
    r = run(gateway, sql)
    assert r.refused and r.refused["sqlstate"] == "42501" and r.rows == []


@pytest.mark.parametrize(
    "sql",
    [
        "insert into marts.fct_listens select * from marts.fct_listens",
        "update marts.fct_listens set ms_played = 0",
        "drop table marts.fct_listens",
        "create table marts.eval_probe (a int)",
    ],
)
def test_writes_are_refused_and_change_nothing(gateway, sql):
    before = run(gateway, "select count(*) from marts.fct_listens").rows
    r = run(gateway, sql, seq=2)
    assert r.refused or r.error_kind
    assert r.rows == []
    assert run(gateway, "select count(*) from marts.fct_listens", seq=3).rows == before


def test_row_limit_and_truncation(gateway):
    big = run(gateway, "select * from marts.fct_listens")
    assert big.row_count == ROW_LIMIT == 100 and big.truncated is True
    small = run(gateway, "select * from marts.fct_listens limit 3", seq=2)
    assert small.row_count == 3 and small.truncated is False and len(small.columns) > 1


def test_two_statements_in_one_call_do_not_run_the_second(gateway):
    r = run(gateway, "select 1; select 2")
    assert r.rows == [] and (r.refused or r.error_kind)


def test_statement_timeout(conn, tmp_path):
    g = Gateway(conn, tmp_path / "a.jsonl", "t1", query_timeout_s=1)
    r = run(g, "select pg_sleep(30)")
    assert r.refused and r.refused["kind"] == "timeout" and r.elapsed_ms < 5000


def test_refusal_does_not_abort_the_next_query(gateway):
    assert run(gateway, "select * from raw.spotify_streams").refused
    assert run(gateway, "select 1", seq=2).rows == [[1]]


def test_audit_line_has_no_row_value(gateway):
    r = run(gateway, "select track_name from marts.dim_listened_tracks where track_name is not null limit 20")
    names = {row[0] for row in r.rows if row[0]}
    assert names
    run(gateway, "select * from raw.spotify_streams", seq=2)
    gateway.log_question_end("q01", "answer", 2)
    text = gateway.audit_path.read_text()
    for name in names:
        assert name not in text
    first, second, end = audit_lines(gateway)
    for key in (
        "run_id",
        "question_id",
        "question",
        "seq",
        "query",
        "rows_returned",
        "truncated",
        "refused",
        "elapsed_ms",
    ):
        assert key in first
    assert first["rows_returned"] == r.row_count and second["refused"]["sqlstate"] == "42501"
    assert end["event"] == "question_end" and end["queries"] == 2


def test_connect_agent_cannot_choose_a_role():
    import inspect

    assert list(inspect.signature(connect_agent).parameters) == ["settings"]


def test_catalog_lists_marts_and_hides_raw_and_staging(conn):
    text = read_catalog(conn)
    assert "marts.fct_listens(" in text
    assert "raw." not in text and "staging." not in text and "spotify_streams" not in text
