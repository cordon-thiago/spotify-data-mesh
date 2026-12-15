# ADR 0005: Star schema for the marts: names only in dimensions, measures computed at runtime

- **Status**: Accepted
- **Date**: 2026-12-15
- **Deciders**: Project owner

## Context

Phase 4 built three dimensions (`dim_listened_tracks`, `dim_listened_episodes`, `dim_listened_audiobooks`) from `fct_listens`. Two things blurred the model before the Phase 5 eval was frozen:

- The dimensions carried precomputed listening measures (`first_listened_at`, `last_listened_at`, `listens`, `hours_listened`). An agent reading only column names and types (configuration A) got `hours_listened` for free, which is the kind of help a contract (Phase 6) or a semantic layer (Phase 7) is meant to add. It also made the baseline look better than it is.
- The fact repeated every descriptive name that the dimensions also hold, so a question about artists could be answered from either table.

## Decision

| Rule | Decision |
| --- | --- |
| Dimensions hold no computed measure | A dimension has its key and its descriptive attributes only. `first_listened_at`, `last_listened_at`, `listens` and `hours_listened` are removed from all three. |
| Fact holds no name | `fct_listens` keeps the three URIs as keys (`spotify_track_uri`, `spotify_episode_uri`, `audiobook_uri`), the measures and the event attributes. `track_name`, `artist_name`, `album_name`, `episode_name`, `episode_show_name` and `audiobook_title` are removed. A name needs a join to its dimension. |
| Chapter title | `audiobook_chapter_title` is removed from the fact. `audiobook_chapter_uri` stays as a degenerate attribute: a chapter is not a dimension. |
| Dimension source | Dimensions are built from `int_streams_deduplicated`, not from the fact, because the fact no longer carries the names. The intermediate layer already drops `ip_addr`, duplicates and private sessions, and the privacy check still covers every mart column. |
| Descriptive value of an item | Unchanged: the value of the most recent listen (largest `start_ts`, ties by largest `listen_id`). A renamed item appears once, and the fact shows its latest name for every listen, not the name at the time of the listen. |
| Content type in a dimension | Same priority as the fact: track, then episode, then audiobook. |

### Runtime formulas

Measures are computed from `fct_listens` when asked, and every consumer must use these definitions:

| Measure | Formula |
| --- | --- |
| `listens` | `count(*)`; every listen counts, completed or not |
| `hours_listened` | `sum(ms_played) / 3600000.0`; podcasts and audiobooks count, split by `content_type` |
| `first_listened_at` | `min(start_ts)` |
| `last_listened_at` | `max(start_ts)` |
| `completed_listens` | `count(*) filter (where is_completed_listen)` (rule in ADR 0003) |

Phase 6 writes these in the contracts; Phase 7 turns them into governed metrics. Until Phase 7 nothing enforces them: the definitions are documentation.

## Alternatives considered

| Option | Why not chosen |
| --- | --- |
| Keep the measures in the dimensions | Leaks contract-like help into the baseline and hides the Phase 6 and 7 deltas. |
| Keep names in both fact and dimension | Two places to answer one question; the join the owner wants to test would be optional. |
| Keep `audiobook_chapter_title` in the fact | The owner chose to remove it; the chapter URI is enough to identify a chapter. |

## Consequences

- Contracts `listens`, `listened_tracks`, `listened_episodes` and `listened_audiobooks` drop columns: a breaking change, version 2.0.0.
- The test that compared each dimension with the fact on listens and hours is replaced by key parity (every URI of the fact is in its dimension and the reverse), plus `relationships` tests on the three keys.
- Questions about names (top artists, distinct artists) need a join of `fct_listens` with `dim_listened_tracks` on `spotify_track_uri`. The key is unique, so the join does not duplicate listens.
- Spec 006 (FR-003, FR-005 and the facts of user story 2) is superseded by this ADR on the measures and on the source of the dimensions.

## Review trigger

Revisit if a dimension needs a measure again for performance, or when the semantic layer (Phase 7) makes the runtime formulas executable.
