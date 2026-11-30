"""Checks on the dbt build output, run against the real database as the real roles.

Covers privacy (no IP address column outside raw), what the agent can read, and that
the dbt role still cannot destroy raw data. A value is never printed or compared by
text: the tests only assert counts, booleans and the database's refusal (SQLSTATE 42501).

The destructive checks use a throwaway table with a unique name. The owner's real table
raw.spotify_streams is never dropped, truncated or altered here.

Tests are skipped when the database, the roles or marts.fct_listens are missing
(run make up, make roles, make load and make dbt-build).
"""

import os
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg import errors

REPO_ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ["POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB", "POSTGRES_PORT", "DBT_PASSWORD", "AGENT_PASSWORD"]


def read_settings():
    """Settings from the environment, falling back to .env."""
    values = {}
    env_file = REPO_ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip()
    return {key: os.environ.get(key) or values.get(key) for key in SETTINGS if os.environ.get(key) or values.get(key)}


def connect(settings, user, password):
    return psycopg.connect(
        host="127.0.0.1",
        port=settings.get("POSTGRES_PORT", "5432"),
        user=user,
        password=password,
        dbname=settings.get("POSTGRES_DB", "spotify_mesh"),
        connect_timeout=3,
        autocommit=True,
    )


def refused(conn, sql):
    """True when the database refuses the statement for lack of privilege, False when it runs.

    Any other error propagates. Neither the statement result nor the error text is returned.
    """
    try:
        conn.execute(sql)
    except errors.InsufficientPrivilege:
        return True
    return False


@pytest.fixture(scope="module")
def settings():
    found = read_settings()
    for key in ("POSTGRES_PASSWORD", "DBT_PASSWORD", "AGENT_PASSWORD"):
        if key not in found:
            pytest.skip(f"{key} not set: see .env.example, then run make roles")
    return found


@pytest.fixture(scope="module")
def owner(settings):
    try:
        conn = connect(settings, settings.get("POSTGRES_USER", "owner"), settings["POSTGRES_PASSWORD"])
    except psycopg.OperationalError:
        pytest.skip("database not reachable: run make up")
    yield conn
    conn.close()


@pytest.fixture(scope="module")
def built(owner):
    """The owner connection, after checking that the dbt build output exists."""
    if owner.execute("select to_regclass('marts.fct_listens')").fetchone()[0] is None:
        pytest.skip("marts.fct_listens does not exist: run make dbt-build first")
    return owner


@pytest.fixture(scope="module")
def dbt(settings, owner):
    try:
        conn = connect(settings, "dbt", settings["DBT_PASSWORD"])
    except psycopg.OperationalError:
        pytest.skip("role dbt cannot connect: run make roles")
    yield conn
    conn.close()


@pytest.fixture(scope="module")
def agent(settings, owner):
    try:
        conn = connect(settings, "agent", settings["AGENT_PASSWORD"])
    except psycopg.OperationalError:
        pytest.skip("role agent cannot connect: run make roles")
    yield conn
    conn.close()


@pytest.fixture
def raw_table(owner):
    """A throwaway table in raw, with one row, owned by the owner like the real table."""
    name = f"raw.t_{uuid.uuid4().hex[:8]}"
    owner.execute(f"CREATE TABLE {name} (x int)")
    owner.execute(f"INSERT INTO {name} VALUES (1)")
    yield name
    owner.execute(f"DROP TABLE IF EXISTS {name}")


# --- SC-004 / FR-005: the IP address stops at the staging layer -----------------------------


def test_no_ip_addr_column_past_staging(built):
    """Only raw and the staging model (restricted, no grant for agent) may hold ip_addr.

    The intermediate layer and everything built from it must not (FR-005).
    """
    count = built.execute(
        """
        select count(*) from information_schema.columns
        where column_name = 'ip_addr'
          and table_schema not in ('raw', 'pg_catalog', 'information_schema')
          and (table_schema, table_name) <> ('staging', 'stg_spotify__streams')
        """
    ).fetchone()[0]
    assert count == 0


# --- SC-007: the agent reads the curated table only ----------------------------------------


def test_agent_reads_fct_listens(built, agent):
    count = agent.execute("select count(*) from marts.fct_listens").fetchone()[0]
    assert count > 0


@pytest.mark.parametrize(
    "relation",
    ["staging.int_streams_deduplicated", "staging.stg_spotify__streams", "raw.spotify_streams"],
)
def test_agent_cannot_read_upstream_layers(built, agent, relation):
    assert refused(agent, f"select count(*) from {relation}")


# --- Phase 2 rule still holds: dbt cannot destroy raw data --------------------------------


def test_dbt_cannot_delete_from_raw(dbt, raw_table):
    assert refused(dbt, f"delete from {raw_table}")


def test_dbt_cannot_drop_raw_table(dbt, raw_table):
    assert refused(dbt, f"drop table {raw_table}")
