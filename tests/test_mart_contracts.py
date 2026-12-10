"""The four mart contracts: described, classified, free of restricted fields, and matching their tables.

Same approach as tests/test_contract.py for spotify_streams. Rules 1 to 6 need no database; rule 7 (property
names, order and types against the live table) is skipped when the database or the marts are missing. A table
column missing from the contract is not checked here: that is rule P2 of tests/test_privacy_marts.py. The lint
is not repeated here, make lint-contract and the commit hooks lint every contract. Only names are printed.
"""

from pathlib import Path

import psycopg
import pytest
import yaml
from test_roles_db import connect, read_settings

REPO_ROOT = Path(__file__).resolve().parents[1]
NAMES = ["listens", "listened_tracks", "listened_episodes", "listened_audiobooks"]
CLASSIFICATIONS = {"restricted", "confidential", "internal"}
UPSTREAM = {
    "listens": "spotify-streams",
    "listened_tracks": "listens",
    "listened_episodes": "listens",
    "listened_audiobooks": "listens",
}
TABLE = {
    "listens": "marts.fct_listens",
    "listened_tracks": "marts.dim_listened_tracks",
    "listened_episodes": "marts.dim_listened_episodes",
    "listened_audiobooks": "marts.dim_listened_audiobooks",
}


def load(name):
    return yaml.safe_load((REPO_ROOT / "contracts" / f"{name}.odcs.yaml").read_text(encoding="utf-8"))


def properties_of(contract):
    schema = contract["schema"]
    assert len(schema) == 1, "the contract describes one table"
    return schema[0]["properties"]


def description_text(contract):
    description = contract["description"]
    parts = description.values() if isinstance(description, dict) else [description]
    return " ".join(str(part) for part in parts).lower()


@pytest.mark.parametrize("name", NAMES)
def test_every_property_is_described(name):  # rule 1
    missing = [p["name"] for p in properties_of(load(name)) if not str(p.get("description", "")).strip()]
    assert not missing, f"{name}: properties without a description: {missing}"


@pytest.mark.parametrize("name", NAMES)
def test_every_property_has_one_valid_classification(name):  # rule 2
    bad = [p["name"] for p in properties_of(load(name)) if p.get("classification") not in CLASSIFICATIONS]
    assert not bad, f"{name}: properties without a valid classification: {bad}"


@pytest.mark.parametrize("name", NAMES)
def test_no_restricted_property_and_no_ip_addr(name):  # rule 3
    props = properties_of(load(name))
    assert [p["name"] for p in props if p["classification"] == "restricted"] == []
    assert "ip_addr" not in {p["name"] for p in props}


def test_classification_of_listens():  # rule 4
    props = {p["name"]: p["classification"] for p in properties_of(load("listens"))}
    assert props["conn_country"] == "confidential"
    assert all(value == "internal" for key, value in props.items() if key != "conn_country")


@pytest.mark.parametrize("name", NAMES[1:])
def test_dimension_properties_are_internal(name):  # rule 4
    assert {p["classification"] for p in properties_of(load(name))} == {"internal"}


@pytest.mark.parametrize("name", NAMES)
def test_physical_name_and_lineage(name):  # rule 5
    contract = load(name)
    assert contract["schema"][0]["physicalName"] == TABLE[name]
    assert UPSTREAM[name] in description_text(contract)


def test_business_rules_of_listens_are_written_in_the_contract():  # rule 6
    text = description_text(load("listens"))
    text += " " + " ".join(str(p["description"]).lower() for p in properties_of(load("listens")))
    for word in ["europe/lisbon", "private", "trackdone", "30000"]:
        assert word in text, f"listens: the contract does not mention {word}"


@pytest.mark.parametrize("name", NAMES[1:])
def test_latest_listen_rule_is_written_in_the_dimension_contracts(name):  # rule 6
    assert "most recent listen" in description_text(load(name))


@pytest.mark.parametrize("name", NAMES)
def test_contract_matches_the_table(name):  # rule 7
    settings = read_settings()
    if "POSTGRES_PASSWORD" not in settings:
        pytest.skip("database settings not found: see .env.example")
    try:
        conn = connect(settings, settings.get("POSTGRES_USER", "owner"), settings["POSTGRES_PASSWORD"])
    except psycopg.OperationalError:
        pytest.skip("database not reachable: run make up")
    schema, _, table = TABLE[name].partition(".")
    with conn:
        rows = conn.execute(
            "select column_name, data_type from information_schema.columns "
            "where table_schema = %s and table_name = %s order by ordinal_position",
            (schema, table),
        ).fetchall()
    if not rows:
        pytest.skip(f"{TABLE[name]} does not exist: run make dbt-build")
    types = dict(rows)
    order = [column for column, _ in rows]
    props = properties_of(load(name))
    names = [p["name"] for p in props]
    missing = [n for n in names if n not in types]
    assert not missing, f"{name}: properties not in the table: {missing}"
    assert names == [column for column in order if column in names], f"{name}: property order differs from the table"
    different = [p["name"] for p in props if p["physicalType"] != types[p["name"]]]
    assert not different, f"{name}: properties whose type differs from the table: {different}"
