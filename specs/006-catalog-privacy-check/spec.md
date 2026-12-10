# Feature Specification: Listened Catalog and Privacy Check

**Feature Branch**: `006-catalog-privacy-check`

**Created**: 2026-12-01

**Status**: Draft

**Input**: User description: "Phase 4: Catalog data product and privacy CI. Add dim_listened_catalog mart keyed by spotify_track_uri (distinct tracks the owner listened to, built from the deduplicated, incognito-excluded intermediate). Add ODCS contracts for the listens (fct_listens) and listened_catalog data products, checked with the Data Contract CLI. Add a test that fails if any restricted field (e.g. ip_addr) appears in any mart, and prove it by deliberately adding ip_addr to a mart and watching the test fail. Scope as defined in .claude/plans/implementation-plan.md section 'Phase 4'."

## Clarifications

### Session 2026-12-01

- Q: Should the catalog cover only music tracks, or also podcast episodes and audiobooks? → A: One dimension per content type (music track, podcast episode, audiobook). Each has its own key that links to `fct_listens` and its own attributes.
- Q: What are the three dimensions called, and how many data products (contracts) do they form? → A: `dim_listened_tracks`, `dim_listened_episodes` and `dim_listened_audiobooks`, one contract each (`listened_tracks`, `listened_episodes`, `listened_audiobooks`); four new contracts including `listens`.
- Q: What happens to a listen with no content type (no track, episode or audiobook identifier)? → A: No new test. The existing `not_null` test on `fct_listens.content_type` (Phase 3) already stops the build on such a listen, so every listen reaching the dimensions has a content type.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Privacy check that fails when a restricted field reaches a mart (Priority: P1)

The owner runs the project's checks and gets a pass only if no mart column is classified restricted (today: the IP address). The check reads the classification from the data contracts, not from a hard-coded list of column names, so a future restricted field is caught the moment it is classified. It runs locally and in CI with the rest of the suite. To prove it works, the owner deliberately adds the IP address column to a mart, sees the check fail naming the model and column (never a value), then removes it and sees the check pass.

**Why this priority**: This is the guard that Phase 3 left open: the build role owns what it builds and could expose a restricted column. Roles and grants stop the agent reading raw, but only this check stops a mart from carrying the field.

**Independent Test**: Run the check on the current marts (pass). Add the IP column to `fct_listens` in a scratch change, rebuild, run the check (fail, naming `fct_listens` and the column). Revert (pass).

**Acceptance Scenarios**:

1. **Given** the current marts, **When** the privacy check runs, **Then** it passes.
2. **Given** a mart that gains a column classified restricted (for example the IP address), **When** the check runs, **Then** it fails and names the model and the column, without printing any data value.
3. **Given** a mart column that exists in the database but is missing from the contracts, **When** the check runs, **Then** it fails, because an unclassified column cannot be proven safe.
4. **Given** the CI workflow, **When** a pull request introduces a restricted column in a mart, **Then** the `checks` status is red with the check named.
5. **Given** the check runs, **When** it reads the database, **Then** it only queries the catalog of column names with a role the database tests already use, and never reads a row of any table.

---

### User Story 2 - Listened catalog: one dimension per content type (Priority: P1)

The owner queries three curated dimensions, one for each content type, each with one row per distinct item they listened to and each keyed by the identifier that links it to `fct_listens`:

- **Music tracks**: keyed by the track identifier; track name, artist, album.
- **Podcast episodes**: keyed by the episode identifier; episode name, show name.
- **Audiobooks**: keyed by the audiobook identifier; audiobook title.

Each row also carries facts about the owner's own listening (first and last listen, number of listens, total hours). Items are never split by name: two items with the same name and different identifiers stay two rows, and the same item played many times is one row. Every dimension is built only from the clean intermediate layer, so private sessions and duplicates are already out and no restricted column can reach it. Each listen in `fct_listens` joins to exactly one dimension row, chosen by its `content_type`.

**Why this priority**: These are the further data products of the mesh, the catalog other products join to (the optional account data in Phase 9 joins on the track identifier), and the "no duplication" eval question ("how many distinct tracks in 2023?") needs a correct distinct key. Separate dimensions give each type a clear join key and only the attributes that make sense for it (an episode has a show, not an artist).

**Independent Test**: Build the dimensions on the sample database. For each type, the row count equals the number of distinct non-null identifiers of that type in `fct_listens`; the key is unique and never null; the sum of listens over the dimension equals the number of listens of that content type in `fct_listens`.

**Acceptance Scenarios**:

1. **Given** `fct_listens`, **When** the dimensions are built, **Then** each has exactly one row per distinct identifier of its content type, and each key is unique and not null.
2. **Given** two different identifiers of the same type with the same name, **When** the dimensions are built, **Then** both rows exist.
3. **Given** an item played several times, **When** the dimensions are built, **Then** its row shows the first and last listen, the listen count and the total hours, and these agree with `fct_listens`.
4. **Given** every listen in `fct_listens`, **When** it is joined to the dimension of its content type on the key, **Then** it matches exactly one row, so no listen is lost or duplicated by the join.
5. **Given** podcast and audiobook listens, **When** the dimensions are built, **Then** none of them appears in the music dimension and none is counted as an artist.
6. **Given** an item heard only in private sessions, **When** the dimensions are built, **Then** it is absent, because the private-session rows are excluded upstream.
7. **Given** an item whose descriptive values differ across its listens, **When** the dimensions are built, **Then** the row holds a single deterministic value for each, and the rule is written in the contract.

---

### User Story 3 - Contracts for the curated data products (Priority: P1)

The owner finds a contract for `listens` and one for each content-type dimension, next to the existing `spotify_streams` contract. Each lists every column of its mart with type, description and classification (restricted, confidential or internal), states the business rules the source does not define (private sessions excluded, completed-listen rule, content-type split, `Europe/Lisbon` as the local zone, how an item's descriptive values are chosen), names its upstream product, and passes the Data Contract CLI lint. The contracts also match the built tables: the same columns, same order and compatible types.

**Why this priority**: Contracts are the documentation configuration B of the agent will read in Phase 6 and the classification source for the privacy check of story 1. Without them the check has nothing to read.

**Independent Test**: Lint both contracts (clean). Run the existing contract-versus-table comparison on the sample database (no difference). Remove one column from a contract and see the comparison fail.

**Acceptance Scenarios**:

1. **Given** the new contracts, **When** the Data Contract CLI lint runs, **Then** all pass with no error.
2. **Given** a built mart, **When** its contract is compared with the table, **Then** every column appears in both with a compatible type, and a missing or extra column fails the comparison.
3. **Given** any contract property, **When** it is read, **Then** it has a description and exactly one classification.
4. **Given** the `listens` contract, **When** the classification of its properties is read, **Then** the connection country is confidential, the IP address does not appear, and every other property is internal.
5. **Given** the pre-commit hooks and CI, **When** a contract is invalid, **Then** the commit is blocked locally and the check is red in CI (the gate from Phase 2b, extended to the new files).

---

### Edge Cases

- A listen has no content type (none of the three identifiers filled): the existing `not_null` test on `content_type` in `fct_listens` already fails the build, so it never reaches the dimensions. No new test.
- An identifier appears in raw with a null name (for example a removed track): the row stays, with null descriptive values, and the contract marks them nullable.
- An item is listened to in both a completed and a skipped way: both count in the listen count; completion is not a dimension attribute.
- The mart has zero rows (empty database): the privacy check still passes and the dimensions build empty without error.
- A column is renamed in a mart but not in its contract: the contract comparison fails.
- A new restricted property is added to a contract (for example a user agent field in a future export): the privacy check fails if any mart exposes the matching column, without any change to the check itself.
- The privacy check must not itself leak: its failure message holds model and column names, never row values.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The project MUST provide one dimension mart per content type: `dim_listened_tracks`, `dim_listened_episodes` and `dim_listened_audiobooks`. Each has one row per distinct item of its type the owner listened to, with the type's identifier as a unique, non-null key that joins to `fct_listens`.
- **FR-002**: Every dimension MUST be built only from the clean intermediate layer or from other marts built from it, never from staging or raw, so duplicates and private sessions are excluded and no restricted column is reachable.
- **FR-003**: Each dimension row MUST carry the descriptive attributes of its type (track: name, artist, album; episode: name, show; audiobook: title) and first listen instant, last listen instant, number of listens and total hours listened, with the same time and hour definitions as `fct_listens`.
- **FR-004**: When an item's descriptive values differ across its listens, the dimension MUST choose one deterministic value per field, and the rule MUST be written in the contract.
- **FR-005**: Every listen in `fct_listens` MUST join to exactly one row of the dimension for its `content_type`. Podcast and audiobook items MUST NOT appear in the music dimension and MUST NOT count as artists.
- **FR-006**: The project MUST provide one contract for `listens` (the `fct_listens` mart) and one for each content-type dimension (`listened_tracks`, `listened_episodes`, `listened_audiobooks`), in the same contract format as `spotify_streams`.
- **FR-007**: Every contract property MUST have a type, a description and exactly one classification: restricted, confidential or internal.
- **FR-008**: The contracts MUST record the rules the source does not define: private sessions excluded and why, the completed-listen rule, the content-type split, `Europe/Lisbon` as the local zone, and the dimensions' descriptive-value rule.
- **FR-009**: Each contract MUST name its upstream product, so the lineage between products is declared: `listens` depends on `spotify_streams`, and each dimension depends on `listens`.
- **FR-010**: Every new contract MUST pass the contract linter (run by the commit hooks and by `make pr-check`, not repeated in the test suite), and MUST match their built tables by column name, order and compatible type; a contract column missing from the table, a different order or a different type MUST fail. A table column missing from the contract is caught by the privacy check (FR-012), so each direction is tested once.
- **FR-011**: The project MUST provide a privacy check that fails when any column of any mart is classified restricted in the contracts, or carries the name of a restricted property of any contract. The name rule also covers every other schema except `raw` and the staging source model, and replaces the hard-coded `ip_addr` check of Phase 3, so one test guards the field.
- **FR-012**: The privacy check MUST also fail when a mart column is absent from the contracts, and when a mart has no contract.
- **FR-013**: The privacy check MUST read classifications from the contracts and column lists from the database catalog, not from a hard-coded list of names, and MUST NOT read row values.
- **FR-014**: A failure of the privacy check MUST name the model and the column and MUST NOT print any data value.
- **FR-015**: The privacy check MUST run in the local `make pr-check` and in CI, on the synthetic sample database only, and MUST NOT touch the owner's database.
- **FR-016**: The project MUST include a documented, repeatable red proof: add the IP column to a mart, see the check fail, revert, see it pass. The proof MUST NOT be committed as a lasting change to a mart.
- **FR-017**: The new models MUST follow the existing conventions: `dim_` naming, one model file per mart, schema tests on keys and accepted values, and one documentation file per folder.
- **FR-018**: Rules with logic in the dimensions (distinct key, descriptive-value choice, listen count, hours and key coverage agreeing with `fct_listens`) MUST have a singular or unit test.
- **FR-019**: The documentation (architecture reference, implementation plan checkpoint, contracts README) MUST be updated to show Phase 4 as done and the new products as implemented.
- **FR-020**: The `agent` role MUST NOT gain any privilege beyond reading the new marts; `sql/roles.sql` is unchanged, and the existing default-privilege tests already prove that `agent` reads what `dbt` builds in `marts`.

### Key Entities

- **Listened tracks (`listened_tracks`)**: product behind `dim_listened_tracks`. One row per distinct track. Key: track identifier. Attributes: track name, artist, album, first listen, last listen, listen count, total hours. Depends on `listens`.
- **Listened episodes (`listened_episodes`)**: product behind `dim_listened_episodes`. One row per distinct podcast episode. Key: episode identifier. Attributes: episode name, show name, plus the same listening facts.
- **Listened audiobooks (`listened_audiobooks`)**: product behind `dim_listened_audiobooks`. One row per distinct audiobook. Key: audiobook identifier. Attributes: audiobook title, plus the same listening facts.
- **Listens (`listens`)**: the data product behind `fct_listens`, built in Phase 3, now with its own contract. One row per listen.
- **Source-aligned product (`spotify_streams`)**: the raw export table and its existing contract. The only product with a restricted property.
- **Classification**: label on each contract property (restricted, confidential, internal) that drives the privacy check and, later, what the agent may read.
- **Privacy check**: automated test comparing contract classifications with the columns that actually exist in the marts.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Each dimension has exactly one row per distinct identifier of its content type: on the sample database its row count equals the distinct count from `fct_listens`, and zero keys are null or repeated.
- **SC-002**: For every item, listen count and total hours in its dimension equal the values recomputed from `fct_listens`, and every listen joins to exactly one dimension row; the difference across all dimensions is zero.
- **SC-003**: All new contracts lint with zero errors and match their tables with zero column differences.
- **SC-004**: Adding the IP column to a mart turns the privacy check red in under 30 seconds on the sample database, with the model and column named and no value printed; removing it turns the check green again.
- **SC-005**: The privacy check also turns red for a mart with no contract, shown once in the red proof; a mart column absent from its contract turns it red in a pure test with synthetic inputs.
- **SC-006**: In a pull request that adds the IP column to a mart, the CI `checks` status is red with the privacy check named (shown on one temporary PR).
- **SC-007**: `make pr-check` stays green and finishes in under 60 seconds, and the owner's database is untouched.
- **SC-008**: Every property in all contracts has a description and one classification; zero properties are unclassified.

## Assumptions

- The catalog is three separate dimensions, one per content type (owner decision, see Clarifications; the catalog is no longer a single `dim_listened_catalog`). Audiobook chapters are not a separate dimension; the audiobook dimension is keyed by the audiobook identifier.
- Each dimension is derived from the clean intermediate layer or from `fct_listens`; the plan decides which, as long as it satisfies FR-002.
- An item's first listen, last listen, listen count and hours use the same definitions as `fct_listens` (start instant, duplicates and private sessions already removed, all listens counted regardless of completion).
- Descriptive values of one item are taken from its most recent listen unless the plan finds a better deterministic rule; the real export is expected to have few or no conflicts.
- Classification of the new properties follows the governance table in the business rules: connection country confidential, everything else internal; no mart property is restricted.
- The privacy check reads classifications from the contracts and column lists from the database catalog of the marts schema. How the contracts are parsed and where the check runs from is a plan decision.
- No eval, agent or semantic-layer work is part of this phase. The dimensions and contracts are prepared for Phases 5 to 7.
- All repository content is in English; the owner's real export is never used by the check, CI or tests, only the synthetic sample.
- The red proof is performed on a scratch change that is reverted; no restricted column is ever committed to a mart.
- Phase 4 has no owner-written (✍️) exercise in the plan.
