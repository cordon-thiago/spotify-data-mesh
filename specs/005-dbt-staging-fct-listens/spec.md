# Feature Specification: Staging and Listens Fact

**Feature Branch**: `005-dbt-staging-fct-listens`

**Created**: 2026-11-22

**Status**: Draft

**Input**: User description: "Phase 3: dbt staging + fct_listens. Clean the raw stream records into a typed staging layer, remove duplicates, the private sessions and the IP address, and publish one curated table of listens with local date, local hour, content type and a completed-listen flag. Tests for each business rule, run in CI. Scope as defined in .claude/plans/implementation-plan.md section 'Phase 3'. The dedup rule and the 30-second threshold are written by the owner (learning exercises)."

## Clarifications

### Session 2026-11-22

- Q: For "hours between 22:00 and 06:00", is each listen classified by its start instant, its end instant, or split across the hours it covers? → A: Start instant (`ts - ms_played`); one row per listen, the whole listen assigned to the hour of its start.
- Q: Do audiobooks enter the curated table as a third `content_type` value, or are they excluded? → A: Third value `audiobook`; counted in hours listened, not counted as artists.

### Session 2026-11-26

- Q: What defines a completed listen? → A: The end reason is `trackdone` and `ms_played` is greater than 30,000 (exclusive). This replaces the earlier default (`ms_played` of at least 30,000, inclusive, independent of the end reason).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Typed staging of the raw records (Priority: P1)

The owner runs the transformation project against the raw table and gets a staging layer with the same records, renamed to the project's conventions and cast to proper types (instants, numbers, booleans). The record's end instant is kept, and the start instant is derived as end minus the milliseconds played. Nothing is dropped or deduplicated at this layer, and `null` booleans stay `null`.

**Why this priority**: Every later rule (dedup, time zone, completion) depends on correct types and on the start/end distinction. A wrong cast here silently corrupts every number downstream.

**Independent Test**: Build staging only. Row count equals the raw table (7,922 on the real export, 2,000 on the sample). Each start instant equals its end instant minus `ms_played`. The 262 `offline` nulls (real export) are still null.

**Acceptance Scenarios**:

1. **Given** the raw table is loaded, **When** staging is built, **Then** it holds exactly one row per raw row, with typed columns.
2. **Given** a raw record with `ts` T and `ms_played` M, **When** staging is built, **Then** its end instant is T and its start instant is T minus M.
3. **Given** a raw record with a `null` boolean, **When** staging is built, **Then** the value stays `null` and is not turned into `false`.
4. **Given** the database role that builds the project, **When** staging is built, **Then** it succeeds with the grants already in place and no manual grant.

---

### User Story 2 - Clean intermediate: no IP, no duplicates, no private sessions (Priority: P1)

The intermediate layer takes staging and removes three things: the IP address column (the only door from restricted data to curated data), exact duplicate records, and records from private (incognito) sessions. What remains is the set of listens that may be analysed.

**Why this priority**: This is where the privacy policy and the "no duplication" rule become real. Dropping the IP here guarantees no curated table can carry it. Duplicates inflate every hour and count.

**Independent Test**: Build the intermediate layer on the real export. The 12 extra duplicate copies are gone, no column holds an IP address, and a synthetic fixture with private-session rows shows them excluded.

**Acceptance Scenarios**:

1. **Given** staging, **When** the intermediate layer is built, **Then** no column of it, or of anything built from it, carries the IP address.
2. **Given** a record that appears more than once under the owner's dedup rule, **When** the layer is built, **Then** exactly one copy remains.
3. **Given** records with the private-session flag set to true, **When** the layer is built, **Then** none of them remains, and the policy reason is written in the project's documentation.
4. **Given** records whose private-session flag is `null` or false, **When** the layer is built, **Then** they remain.

---

### User Story 3 - Listens fact with local time, content type and completion (Priority: P1)

The owner queries one curated table, one row per listen, with the local date and local hour in `Europe/Lisbon`, the content type (music, podcast or audiobook, from which fields are filled, never from the file name), and a flag telling whether the listen was completed (it ended because the track finished, and more than 30 seconds were played). The owner can answer "how many hours did I listen between 22:00 and 06:00" and the answer matches a hand calculation.

**Why this priority**: This is the product of the phase and the table the agent will read in the evaluation. The time zone, the content type and the completion rule are three of the evaluation's traps.

**Independent Test**: Run the build, then sum hours for listens whose local hour is between 22:00 and 06:00 and compare with a hand calculation over a small sample of records chosen by the owner. They match.

**Acceptance Scenarios**:

1. **Given** a record ending at a UTC instant, **When** the fact is built, **Then** its local date and hour are those of `Europe/Lisbon` at that instant, including across the daylight-saving changes.
2. **Given** a music, a podcast and an audiobook record, **When** the fact is built, **Then** each gets the content type matching its filled fields, whatever file it came from.
3. **Given** records with `ms_played` just below, at and just above 30,000 and with end reason `trackdone` or another reason, **When** the fact is built, **Then** the completion flag is true only when the end reason is `trackdone` and `ms_played` is greater than 30,000 (exactly 30,000 is not completed).
4. **Given** the fact, **When** its columns are listed, **Then** it has no restricted field.

---

### User Story 4 - Rules are tested and the build runs in CI (Priority: P2)

Each business rule is checked by an automatic test: keys are unique, content types and other categorical values are among the accepted ones, nullable booleans are allowed to be `null`, timestamps fall in a plausible range, one custom check covers a rule of the project, and one unit test covers the time zone conversion with known inputs and outputs. The same full build and tests run in the pull-request check, on the sample data, so a rule change that breaks a number turns the status red.

**Why this priority**: Rules without tests drift. It is P2 because the tables (P1) must exist before they can be tested, but the phase is not done without it.

**Independent Test**: Run the full build locally: green. Break a rule on purpose (for example, change the threshold test expectation or the time zone) and confirm a named test fails. Open a PR and see the check run the same build on the sample.

**Acceptance Scenarios**:

1. **Given** the built tables, **When** the tests run, **Then** all pass on the sample data and on the real export.
2. **Given** a deliberately wrong conversion, **When** the unit test runs, **Then** it fails and names the expected and actual local hour.
3. **Given** a pull request, **When** the check runs, **Then** it includes the full build and tests on the sample data and fails the status if any fails.
4. **Given** the check runs in CI, **When** it finishes, **Then** it has not touched the owner's database or the real export.

---

### Edge Cases

- A record ends within the daylight-saving change hour (the clock repeats or skips an hour): local hour must still be correct, and the unit test covers one such instant.
- A record's start instant falls on the previous local day or hour from its end (a listen crossing midnight): the local date and hour use the **start** instant, as stated in the assumptions.
- `ms_played` of 0: kept; not completed; counts zero hours.
- `ms_played` exactly 30,000: not completed (the threshold is exclusive: more than 30,000 is needed).
- Long play that ended for another reason (for example a skip): not completed, whatever `ms_played`.
- Empty strings in descriptor fields (for example `episode_show_name`): not treated as `null`, and the content type still follows the filled group.
- Two records identical except for one field: not duplicates under the rule the owner writes; the rule must say which fields define identity.
- A record with the private-session flag `null`: kept (only `true` is excluded). The real export has none.
- An export that later contains audiobooks: they get their own content type value; the real export has none today.
- The raw table is empty: the build succeeds and the tables are empty; the dbt tests pass on zero rows. Only the check that the agent reads at least one row of `fct_listens` (SC-007) needs rows and fails on an empty table.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The project MUST provide a transformation project connected to the local database, with the raw table declared as the source of every model.
- **FR-002**: Staging MUST hold exactly one row per raw row, renamed to the project's conventions and cast to typed columns, with no row removed.
- **FR-003**: Staging MUST derive each record's start instant as its end instant minus its milliseconds played, and MUST keep the end instant.
- **FR-004**: Staging and every later table MUST keep `null` in the nullable booleans as `null`.
- **FR-005**: The intermediate layer MUST NOT contain the IP address column, and no table built from it may.
- **FR-006**: The intermediate layer MUST keep exactly one copy of each record that is a duplicate under the dedup rule, which the owner writes (✍️ learning exercise).
- **FR-007**: The intermediate layer MUST exclude records whose private-session flag is true, and the project MUST record this policy and its reason in the data contract or documentation.
- **FR-008**: The listens fact MUST have one row per remaining listen and carry the local date, local hour (0 to 23) and day of week in `Europe/Lisbon`, computed from the start instant.
- **FR-009**: The listens fact MUST carry a content type derived from which descriptor fields are filled (music, podcast or audiobook), never from the file name.
- **FR-010**: The listens fact MUST carry a completion flag, written by the owner (✍️ learning exercise): true when the end reason is `trackdone` and `ms_played` is greater than 30,000 ms (the owner's decision of 2026-11-26, replacing the earlier default of a threshold alone, inclusive, independent of the end reason).
- **FR-011**: Tests MUST cover: key uniqueness, accepted values for categorical fields, permitted `null` booleans, a plausible range for the timestamps, one custom check of a business rule, and one unit test of the time zone conversion with known input and output.
- **FR-012**: The full build and tests MUST run on the sample data in the pull-request check, in the same way as locally, and MUST fail the status if any test fails.
- **FR-013**: The build MUST run under the existing build role without extra manual grants, and MUST NOT widen what the agent role can read (the agent still reads only the schemas Phase 2 allows).
- **FR-014**: Real data values MUST NOT appear in any committed file, test fixture, log or output; only names, counts and types (constitution, privacy rules).
- **FR-015**: The dedup rule and the completion threshold MUST be written by the owner; the assistant prepares everything around them but writes them only on explicit request.

### Key Entities

- **Raw stream record**: One row of the loaded export, 23 source fields, end instant in UTC. Source of everything; restricted field present.
- **Staged stream**: Same records, typed and renamed, with start and end instants. No rows removed.
- **Deduplicated stream**: Staged streams without the IP column, exact duplicates and private-session records.
- **Listen**: One row of the fact. Identity is the owner's dedup key. Attributes: start and end instants, local date, local hour, day of week, content type, milliseconds played, completion flag, descriptors (track, artist, album, episode, show, platform, country, behaviour flags).
- **Content type**: music, podcast or audiobook, from the filled descriptor group.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: One command builds all layers and runs all tests green on the sample data (always verified, also in the pull-request check) and on the real export (verified when the owner chooses to load it locally, never in CI).
- **SC-002**: Staging row count equals the raw row count (7,922 on the real export) and the listens count equals staging minus the duplicates and private sessions removed; the removed counts are reported.
- **SC-003**: The owner's hand calculation of hours listened between 22:00 and 06:00 (Lisbon time) on a chosen subset equals the table result exactly.
- **SC-004**: Zero columns holding the IP address in any table outside the raw schema, except the staging model `stg_spotify__streams`, which keeps it by design and is not readable by the agent role (FR-005, FR-013).
- **SC-005**: A deliberately wrong time zone conversion or threshold is caught by a named failing test in under one build run.
- **SC-006**: The pull-request check covers the build and tests and finishes in under 3 minutes on the sample data.
- **SC-007**: The agent role still cannot read the raw schema or the IP address after the phase (Phase 2 checks remain green).

## Assumptions

- Local date and hour come from the **start** instant (end minus played), confirmed in clarification: the whole listen is assigned to the hour of its start, with no splitting across hours. The end instant stays available.
- Audiobooks get a third content type value, confirmed in clarification; the real export has none, so this is tested only on synthetic data. (Resolves the open decision in business-rules.md in favour of the plan's proposal.)
- Podcasts and audiobooks count in hours listened, split by content type; the artist dimension counts only music (Phase 7).
- Private sessions are excluded by policy (Phase 3 resolution of the open decision); the real export has none, so this is tested on synthetic data.
- A completed listen is one that ended with reason `trackdone` and played more than 30 seconds (exclusive). A listen with a null end reason is not completed; the real export has no null end reason. This changes the earlier default and the definition of `completed_listens` in the business rules (see ADR 0003).
- The dedup key is chosen by the owner; the 12 exact duplicate copies seen in the real export are the minimum the rule must remove.
- The transformation tool is dbt v2 with the experimental Postgres adapter, as decided in ADR 0001; exit path is dbt Core 1.11.
- Schemas, roles and the build role already exist (Phase 2); the curated table lives in the `marts` schema and staging in `staging`.
- The contract for the listens product and the "no restricted field in marts" test belong to Phase 4; this phase only guarantees by construction that no restricted field passes the intermediate layer.
- The empty-table edge case is covered by the design of the tests (generic and singular tests pass on zero rows; unit tests use mocked rows), not by a dedicated run. The owner accepted this risk in the analysis step; a future test that needs rows must account for it.
- Out of scope: catalog dimension (Phase 4), semantic layer and metrics (Phase 7), agent and evaluation (Phases 5 to 8).
