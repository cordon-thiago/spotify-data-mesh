"""Database connections for the eval.

connect_agent is the only connection the model can reach: the user name is the literal "agent" and there is
no parameter to choose another role. connect_dbt is for the validator and the sample guard; it is never
reachable from agent/gateway.py or agent/config_a.py.
"""

import psycopg


def _connect(settings, user, password):
    return psycopg.connect(
        host="127.0.0.1",
        port=settings.get("POSTGRES_PORT", "5432"),
        user=user,
        password=password,
        dbname=settings.get("POSTGRES_DB", "spotify_mesh"),
        connect_timeout=5,
        autocommit=False,
    )


def connect_agent(settings):
    return _connect(settings, "agent", settings["AGENT_PASSWORD"])


def connect_dbt(settings):
    return _connect(settings, "dbt", settings["DBT_PASSWORD"])
