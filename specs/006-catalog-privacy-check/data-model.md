# Data Model: Listened Catalog and Privacy Check

Source for all three dimensions: `ref('fct_listens')` (Phase 3). Schema `marts`, materialized as tables, built by the `dbt` role, readable by `agent` through default privileges.

## Common rule

For each dimension, take the listens of its content type (key not null), group by key, and:

| Column | Definition |
| --- | --- |
| key | The type's identifier (see below). Unique, not null. |
| descriptive attributes | Values of the most recent listen of the key: largest `start_ts`, ties by largest `listen_id` (research R2). |
| `first_listened_at` | `min(start_ts)` of the key's listens (timestamptz, UTC instant of the start). |
| `last_listened_at` | `max(start_ts)`. |
| `listens` | `count(*)`: every listen counts, completed or not. |
| `hours_listened` | `sum(ms_played) / 3,600,000.0` (numeric). |

## dim_listened_tracks

Grain: one row per `spotify_track_uri` (`content_type = 'music'`).

| Column | Type | Classification | Note |
| --- | --- | --- | --- |
| `spotify_track_uri` | text | internal | Key. |
| `track_name` | text | internal | Nullable. |
| `artist_name` | text | internal | Nullable. The only dimension with an artist: podcasts and audiobooks never count as artists. |
| `album_name` | text | internal | Nullable. |
| `first_listened_at` | timestamptz | internal | |
| `last_listened_at` | timestamptz | internal | |
| `listens` | bigint | internal | |
| `hours_listened` | numeric | internal | |

## dim_listened_episodes

Grain: one row per `spotify_episode_uri` (`content_type = 'podcast'`).

| Column | Type | Classification | Note |
| --- | --- | --- | --- |
| `spotify_episode_uri` | text | internal | Key. |
| `episode_name` | text | internal | Nullable. |
| `episode_show_name` | text | internal | Nullable. |
| `first_listened_at`, `last_listened_at`, `listens`, `hours_listened` | as above | internal | |

## dim_listened_audiobooks

Grain: one row per `audiobook_uri` (`content_type = 'audiobook'`). Chapters are not a dimension; a chapter listen counts for its audiobook.

| Column | Type | Classification | Note |
| --- | --- | --- | --- |
| `audiobook_uri` | text | internal | Key. |
| `audiobook_title` | text | internal | Nullable. |
| `first_listened_at`, `last_listened_at`, `listens`, `hours_listened` | as above | internal | |

No dimension holds `conn_country` or any restricted column; they carry no per-listen attribute besides the aggregates above.

## Relationships

```text
fct_listens (content_type = 'music')     }o--|| dim_listened_tracks      on spotify_track_uri
fct_listens (content_type = 'podcast')   }o--|| dim_listened_episodes    on spotify_episode_uri
fct_listens (content_type = 'audiobook') }o--|| dim_listened_audiobooks  on audiobook_uri
```

A listen joins to exactly one row of the dimension of its type (FR-005). `fct_listens.content_type` is never null: the Phase 3 `not_null` test already guarantees it, so no new test is needed.

## Tests

| Test | Kind | Rule |
| --- | --- | --- |
| key `unique`, `not_null` on each dimension | generic | FR-001. Only the key: the other columns cannot be null by construction (`count(*)`, and `start_ts` and `ms_played` are not null upstream), so no test on them. |
| `assert_dimension_facts_match_fact` | singular | per key, `listens` and `hours_listened` equal values recomputed from `fct_listens`, and the set of keys equals the set of keys of the listens of that type: no listen is left without a row, no row without a listen (SC-001, SC-002, FR-005) |
| `dim_listened_tracks_latest_values` | unit | two listens of one URI with different names: the later one wins; same-name different URIs stay two rows |

Each dimension has the unit test for its own descriptive columns (three unit tests with the same pattern; the tracks one also covers the same-name case).

## Contract layout

One file per product in `contracts/`, same shape as `spotify_streams.odcs.yaml`: `apiVersion v3.1.0`, `kind DataContract`, `id`, `name`, `version 1.0.0`, `status active`, `domain listening`, `description` (purpose, limitations, usage with the upstream), `roles` (`dbt` write, `agent` read), one `schema` entry with `physicalName: marts.<table>`, `physicalType: table`, and one property per column with `logicalType`, `physicalType` (PostgreSQL spelling), `required`, `classification`, `description`. Business rules recorded:

| Contract | Rules written in it |
| --- | --- |
| `listens` | private sessions excluded and why (ADR 0003), duplicates removed, completed-listen rule, content-type split, `Europe/Lisbon` local time from the start instant, `ip_addr` absent |
| `listened_tracks` | key, latest-listen rule for descriptive values, `listens` counts every listen, artist only for music |
| `listened_episodes` | key, latest-listen rule, show instead of artist |
| `listened_audiobooks` | key, latest-listen rule, chapters roll up to the audiobook |

Lineage: each dimension contract names `listens` as upstream; `listens` names `spotify_streams`.
