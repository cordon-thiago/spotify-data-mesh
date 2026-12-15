"""Settings for the eval: environment first, .env second. A value is never printed or put in a message."""

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
NAMES = [
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DB",
    "POSTGRES_PORT",
    "DBT_PASSWORD",
    "AGENT_PASSWORD",
    "OPENROUTER_API_KEY",
    "EVAL_MODEL",
]


class SettingsError(Exception):
    """A required setting is missing. The message names settings only, never a value."""


def read_settings(env_file=None):
    """Return the known settings that have a non-empty value."""
    values = {}
    path = Path(env_file) if env_file else REPO_ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip()
    return {name: os.environ.get(name) or values[name] for name in NAMES if os.environ.get(name) or values.get(name)}


def require(settings, names):
    missing = [name for name in names if not settings.get(name)]
    if missing:
        raise SettingsError("missing settings: " + ", ".join(missing))
