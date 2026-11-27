# Contract: model interfaces

What each model promises to the next reader. The fact is the interface the agent and the Phase 4 contract will use; the others are internal.

## `marts.fct_listens` (public)

- **Grain**: one row per listen after deduplication, excluding private sessions.
- **Readers**: role `agent` (select only, by the default privileges of Phase 2); nobody writes except `dbt`.
- **Guarantees**: `listen_id` unique and not null; `content_type` in `{music, podcast, audiobook}`; `hour_of_day` 0 to 23; `local_date`, `hour_of_day`, `day_of_week` from `start_ts` in `Europe/Lisbon`; booleans nullable; no column derived from `ip_addr`.
- **Classification of columns**: `conn_country` confidential; everything else internal. No restricted column.
- **Stability**: column names above follow the constitution's naming (`content_type`, `local_date`, `hour_of_day`, `day_of_week`, `is_completed_listen`). Renaming a column after Phase 4 is a breaking change.

## `staging.int_streams_deduplicated` (internal)

- Only door from `raw` to `marts`. No `ip_addr`. Read by `fct_listens` only; not readable by `agent`.

## `staging.stg_spotify__streams` (internal)

- Typed copy of raw with `start_ts` and `end_ts`. Contains `ip_addr`; not readable by `agent`.

## Source `raw.spotify_streams`

- Declared in `_spotify__sources.yml`. Read by `dbt` role (select). Owner loads it; dbt never writes to `raw`.
