"""The privacy check: restricted names stay out of every schema past staging, and marts match their contracts.

Rules are in specs/006-catalog-privacy-check/contracts/privacy-check.md:
P1  a column named like a restricted contract property, in any schema except raw and stg_spotify__streams;
P2  a mart column that its contract does not list;
P3  a mart table with no contract.
The rules are one pure function over plain data, tested with synthetic inputs and no database. Two database
tests run it on the live catalog and on a rolled-back probe table. No row of any table is ever read, and every
message holds names only, never a value.
"""

from pathlib import Path

import psycopg
import pytest
import yaml
from test_roles_db import connect, read_settings

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = sorted((REPO_ROOT / "contracts").glob("*.odcs.yaml"))
ALLOWED_RESTRICTED_HOLDERS = {("staging", "stg_spotify__streams")}
EXCLUDED_SCHEMAS = ("raw", "pg_catalog", "information_schema")

CATALOG_QUERY = """
    select table_schema, table_name, column_name
    from information_schema.columns
    where table_schema not in ('raw', 'pg_catalog', 'information_schema')
    order by table_schema, table_name, ordinal_position
"""


def find_violations(restricted_names, mart_contracts, columns):
    """Return the sorted privacy violations as messages of names only.

    restricted_names: set of column names classified restricted in any contract.
    mart_contracts: {mart table name: set of property names of its contract}.
    columns: iterable of (schema, table, column) from the catalog.
    """
    violations = set()
    mart_tables = set()
    for schema, table, column in columns:
        if schema == "marts":
            mart_tables.add(table)
        if (
            column in restricted_names
            and schema not in EXCLUDED_SCHEMAS
            and (schema, table) not in ALLOWED_RESTRICTED_HOLDERS
        ):
            violations.add(f"{schema}.{table}.{column}: restricted (P1)")
        if schema == "marts" and table in mart_contracts and column not in mart_contracts[table]:
            violations.add(f"marts.{table}.{column}: not in contract (P2)")
    for table in mart_tables - set(mart_contracts):
        violations.add(f"marts.{table}: no contract (P3)")
    return sorted(violations)


def load_contracts():
    """Read every contract: the restricted names, and the property names of each mart contract."""
    restricted = set()
    marts = {}
    for path in CONTRACTS:
        contract = yaml.safe_load(path.read_text(encoding="utf-8"))
        for entry in contract.get("schema", []):
            for prop in entry.get("properties", []):
                if prop.get("classification") == "restricted":
                    restricted.add(prop["name"])
            schema, _, table = str(entry.get("physicalName", "")).partition(".")
            if schema == "marts":
                marts[table] = {prop["name"] for prop in entry.get("properties", [])}
    return restricted, marts


# --- pure rules, synthetic data --------------------------------------------------------------

RESTRICTED = {"ip_addr"}
MARTS = {"fct_listens": {"listen_id", "conn_country"}}


def test_clean_catalog_passes():
    columns = [
        ("staging", "stg_spotify__streams", "ip_addr"),
        ("staging", "int_streams_deduplicated", "listen_id"),
        ("marts", "fct_listens", "listen_id"),
        ("marts", "fct_listens", "conn_country"),
    ]
    assert find_violations(RESTRICTED, MARTS, columns) == []


def test_p1_restricted_name_in_a_mart_even_if_its_contract_lists_it_as_internal():
    marts = {"fct_listens": {"listen_id", "ip_addr"}}
    columns = [("marts", "fct_listens", "listen_id"), ("marts", "fct_listens", "ip_addr")]
    assert find_violations(RESTRICTED, marts, columns) == ["marts.fct_listens.ip_addr: restricted (P1)"]


def test_p1_restricted_name_in_the_intermediate_layer():
    columns = [("staging", "int_streams_deduplicated", "ip_addr")]
    assert find_violations(RESTRICTED, MARTS, columns) == ["staging.int_streams_deduplicated.ip_addr: restricted (P1)"]


def test_p1_allows_only_the_staging_source():
    columns = [("staging", "stg_spotify__streams", "ip_addr"), ("raw", "spotify_streams", "ip_addr")]
    assert find_violations(RESTRICTED, MARTS, columns) == []


def test_p2_mart_column_missing_from_its_contract():
    columns = [("marts", "fct_listens", "listen_id"), ("marts", "fct_listens", "new_column")]
    assert find_violations(RESTRICTED, MARTS, columns) == ["marts.fct_listens.new_column: not in contract (P2)"]


def test_p3_mart_table_without_a_contract():
    columns = [("marts", "fct_listens", "listen_id"), ("marts", "dim_unknown", "key")]
    assert find_violations(RESTRICTED, MARTS, columns) == ["marts.dim_unknown: no contract (P3)"]


def test_messages_hold_names_only():
    columns = [("marts", "zz_probe", "ip_addr")]
    for message in find_violations(RESTRICTED, MARTS, columns):
        assert "=" not in message and "'" not in message


def test_contracts_are_found_and_every_restricted_name_is_known():
    restricted, marts = load_contracts()
    assert "ip_addr" in restricted
    assert {"fct_listens"} <= set(marts)


# --- live catalog ----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def owner():
    settings = read_settings()
    if "POSTGRES_PASSWORD" not in settings:
        pytest.skip("database settings not found: see .env.example")
    try:
        conn = connect(settings, settings.get("POSTGRES_USER", "owner"), settings["POSTGRES_PASSWORD"])
    except psycopg.OperationalError:
        pytest.skip("database not reachable: run make up")
    if conn.execute("select to_regclass('marts.fct_listens')").fetchone()[0] is None:
        conn.close()
        pytest.skip("marts.fct_listens does not exist: run make dbt-build")
    yield conn
    conn.close()


def live_violations(conn):
    restricted, marts = load_contracts()
    return find_violations(restricted, marts, conn.execute(CATALOG_QUERY).fetchall())


def test_real_marts_pass_the_privacy_check(owner):
    assert live_violations(owner) == []


def test_red_proof_restricted_column_in_a_probe_table(owner):
    """A probe table with ip_addr makes the check fail; the transaction is rolled back, nothing is left."""
    owner.autocommit = False
    try:
        owner.execute("create table marts.zz_privacy_probe (ip_addr inet)")
        violations = live_violations(owner)
    finally:
        owner.rollback()
        owner.autocommit = True
    assert "marts.zz_privacy_probe.ip_addr: restricted (P1)" in violations
    assert "marts.zz_privacy_probe: no contract (P3)" in violations
    assert owner.execute("select to_regclass('marts.zz_privacy_probe')").fetchone()[0] is None
