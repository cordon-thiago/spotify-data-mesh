# ADR 0003: Business rules for a listen: identity, completion, private sessions, local time

- **Status**: Accepted
- **Date**: 2026-11-27
- **Deciders**: Project owner

## Context

Phase 3 turns the raw stream records into one curated table, `marts.fct_listens`. Several questions have no technical answer, only a business one, and every metric of the later phases (`hours_listened`, `completed_listens`, `skip_rate`, the eval answers) depends on them. The constitution asks for an ADR for the private-session policy and the completed-listen threshold; the other rules are recorded here too so they are in one place. Details: [specs/005-dbt-staging-fct-listens/](../../specs/005-dbt-staging-fct-listens/).

## Decision

| Rule | Decision | Where it lives |
| --- | --- | --- |
| Identity of a listen (duplicates) | Two records are the same listen when `start_ts` and the three content URIs (`spotify_track_uri`, `spotify_episode_uri`, `audiobook_chapter_uri`) are equal. One row is kept; `listen_id` is the md5 of those four values. Written by the owner. | `dbt/models/intermediate/int_streams_deduplicated.sql` |
| Completed listen | `reason_end = 'trackdone'` and `ms_played > 30000` (exclusive: exactly 30 s is not completed). A null end reason is not completed, and the flag is never null. Written by the owner; it replaces the earlier default of 30 s. | `dbt/macros/is_completed_listen.sql` |
| Private sessions | Records with `incognito_mode = true` are excluded from the intermediate layer and therefore from everything curated. `false` and `null` stay. Reason: those are sessions the user chose not to leave in their history; excluding them follows that intent and keeps them out of what the agent reads. | `int_streams_deduplicated.sql` |
| Local time | `local_date`, `hour_of_day` (0 to 23) and `day_of_week` (ISO, 1 = Monday to 7 = Sunday) come from the **start instant** (`ts - ms_played`) converted to `Europe/Lisbon`. A listen is not split across hours. The zone is the variable `local_timezone` in `dbt_project.yml`. | `dbt/macros/local_time.sql`, `dbt_project.yml` |
| Content type | `music` when `spotify_track_uri` is filled, `podcast` when `spotify_episode_uri` is filled, `audiobook` when `audiobook_uri` is filled; decided by the filled fields, never by the file name (the real export mixes podcasts into the "video" files). | `dbt/models/marts/fct_listens.sql` |
| Podcasts | Count in listening time, split by `content_type`. | `fct_listens` (`content_type`) |

The constitution was amended to 1.0.3 for the audiobook content type.

## Alternatives considered

| Option | Why not chosen |
| --- | --- |
| Identity from all columns | `source_file` and `loaded_at` differ between copies, so duplicates would stay. |
| Completed at `ms_played >= 30000` with any end reason | Counts skipped tracks that happened to run 30 s; the owner wants a finished track. |
| Keep private sessions, flag them | The flag would have to be remembered by every consumer, including the agent; exclusion is enforced once. |
| Hour from the end instant, or split a listen across hours | The start instant is simpler to state and test; splitting makes one listen several rows or fractions. |
| `dow` (0 = Sunday) for the weekday | Easy to misread; ISO numbering is documented in the model description. |

## Consequences

- Hours listened in private mode cannot be answered from curated data; the right answer to that eval question explains the exclusion.
- Changing any rule changes the expected values of the unit tests `fct_listens_completion_and_content_type` and `fct_listens_local_time_lisbon`; those tests are the proof that a change is intentional (Phase 3 showed them failing when the threshold or the zone was changed).
- The dedup key ignores differences outside the four columns: two records that differ only in another field collapse to one. The sample has 3 such copies; the real export has 12 exact copies.
- Exactly 30 s played is not completed.

## Review trigger

Revisit when the eval (Phase 5 onward) shows the agent or the owner reading a rule differently from the model, when a new content type appears in the export, or when the owner moves time zone.
