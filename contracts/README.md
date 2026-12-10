# contracts

One ODCS data contract (YAML) per data product: `spotify_streams` (Phase 2), then `listens`, `listened_tracks`, `listened_episodes` and `listened_audiobooks` (Phase 4). The Data Contract CLI validates the files.

Every property carries a classification:

| Classification | Meaning | Example |
| --- | --- | --- |
| `restricted` | Direct identifier or personal data. Owner and `dbt` only; never in a mart, the semantic layer or the agent. | `ip_addr` |
| `confidential` | Kept in curated products, shared with care. | `conn_country` |
| `internal` | Ordinary listening data. | track, artist, `ts`, `ms_played` |

```bash
make lint-contract        # validate every contracts/*.odcs.yaml
uv run pytest tests/test_contract.py        # spotify_streams: lint, classification rules, match with the raw table
uv run pytest tests/test_mart_contracts.py  # the four mart contracts: described, classified, match with their tables
uv run pytest tests/test_privacy_marts.py   # fails if a restricted name reaches any schema past staging, or a mart drifts from its contracts
```

`physicalType` is written in PostgreSQL's own spelling, so the test compares it directly with the table. If you change the table, change the contract; the test names the field that differs. The mart contracts also name their upstream product in `description.usage` and in a `customProperties` entry `upstream`. The privacy check reads the restricted names from the contracts, so classifying a new property as `restricted` extends the check with no code change.
