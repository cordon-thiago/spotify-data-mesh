# Data Model: Staging and Listens Fact

Three layers over `raw.spotify_streams` (23 export fields plus `source_file` and `loaded_at`, defined in `sql/raw_spotify_streams.sql`). Column details of what other phases read are in [contracts/models.md](contracts/models.md).

## Lineage

```text
raw.spotify_streams  (restricted: ip_addr)
   -> staging.stg_spotify__streams        view   typed, start/end instants, nothing removed
   -> staging.int_streams_deduplicated    view   no ip_addr, duplicates out, private sessions out
   -> marts.fct_listens                   table  local time, content_type, is_completed_listen
```

## stg_spotify__streams (1 row per raw row)

| Column | Type | Rule |
| --- | --- | --- |
| `end_ts` | timestamptz | `ts` as is (UTC, end of the stream) |
| `start_ts` | timestamptz | `end_ts - ms_played` milliseconds |
| `ms_played` | integer | as is, never negative |
| all other raw columns | as raw | renamed only where the project name differs; booleans stay nullable |
| `ip_addr` | inet | kept here; `agent` has no grant on `staging` |

Invariant: row count equals the raw table (FR-002).

## int_streams_deduplicated (1 row per distinct listen)

- Drops `ip_addr`, `source_file`, `loaded_at` (load metadata would make copies look different).
- ✍️ Identity key (owner): columns that define "the same listen", one row kept per key. Produces `listen_id` (md5 of the key columns).
- Excludes rows with `incognito_mode = true`; `false` and `null` stay (FR-007).
- Invariant: `count(*) = count(distinct listen_id)`; no column holds an IP address.

## fct_listens (1 row per listen)

| Column | Type | Rule |
| --- | --- | --- |
| `listen_id` | text | from the intermediate layer, unique, not null |
| `start_ts`, `end_ts` | timestamptz | between 2008-10-01 and now plus one day |
| `local_date` | date | `start_ts` in `Europe/Lisbon` |
| `hour_of_day` | integer | 0 to 23, `start_ts` in `Europe/Lisbon` |
| `day_of_week` | integer | ISO, 1 = Monday to 7 = Sunday, `start_ts` in `Europe/Lisbon` |
| `content_type` | text | `music`, `podcast` or `audiobook`, from the filled URI group |
| `ms_played` | integer | as is |
| `is_completed_listen` | boolean | ✍️ `reason_end = 'trackdone'` and `ms_played > 30000` (owner's rule of 2026-11-26); null `reason_end` is not completed |
| descriptors | text | track, artist, album, track URI; episode, show, episode URI; audiobook title, URI, chapter URI, chapter title |
| `platform`, `conn_country` | text | `conn_country` is confidential, kept |
| `reason_start`, `reason_end` | text | as is |
| `shuffle`, `skipped`, `offline`, `incognito_mode` | boolean | nullable, never coerced; `incognito_mode` is false or null in the fact |

Not in the fact: `ip_addr`, `offline_timestamp`, `source_file`, `loaded_at`.

## State and edge cases

No state transitions. Edge cases from the spec map to rows in `sample_data/` (duplicates 3, private sessions, audiobooks, daylight-saving instants, zero and exactly-30-second plays) and to the unit test.
