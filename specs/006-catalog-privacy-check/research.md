# Research: Listened Catalog and Privacy Check

Decisions for the open items of [plan.md](plan.md). Each has the decision, the reason, the alternatives and, where it matters, the risk.

## R1. What the dimensions are built from

- **Decision**: `ref('fct_listens')`, one model per content type, filtered on the key being not null (tracks: `spotify_track_uri`; episodes: `spotify_episode_uri`; audiobooks: `audiobook_uri`).
- **Reason**: FR-002 allows other marts built from the intermediate layer. Counts, hours and the join rule then agree with the fact by construction (SC-002). `fct_listens` already carries the local time, so first and last listen use the same instant as the fact. The privacy chain is unchanged: marts only read marts.
- **Alternatives**: `int_streams_deduplicated` directly: would repeat the content-type and hour logic and could drift from the fact. Staging or raw: forbidden by FR-002.
- **Risk**: a dimension depends on the fact, so a change in `fct_listens` ripples. Accepted; dbt build order and the join test catch it.

## R2. Choosing one descriptive value per item

- **Decision**: take the values of the most recent listen of the item (largest `start_ts`, ties broken by `listen_id`), with `row_number() over (partition by key order by start_ts desc, listen_id desc)`. All descriptive columns of one row come from that single listen, so name, artist and album stay consistent with each other.
- **Reason**: deterministic, explainable in one sentence in the contract (FR-004), and consistent across columns (picking each field separately could mix an artist from one listen with an album of another). The latest value is the most likely to be the current metadata.
- **Alternatives**: most frequent value per field (needs a tie-break and can mix fields); `min`/`max` per field (arbitrary, can mix fields); first listen (stale metadata).
- **Check**: a unit test with two listens of one track whose names differ.

## R3. What the privacy check compares

- **Decision**: three sets. (a) Restricted names: every property with `classification: restricted` in any contract in `contracts/` (today `ip_addr`). (b) Columns: `information_schema.columns` for all schemas except `raw`, grouped by table; the name rule uses all of them, the contract rules only `marts`. (c) The contract of each mart table, found by the contract's `physicalName` (`marts.<table>`). The check fails when a mart table has no contract, when a mart column is missing from its contract, or when the column name is a restricted property of any contract (the mart's own contract included); the name rule applies to every schema except `raw` and the staging source model.
- **Reason**: FR-011 to FR-013. The name rule catches the sneaky case where someone adds `ip_addr` to a mart contract with the classification `internal`; the name is restricted in the source contract, so it fails anyway. Comparing the live catalog, not the dbt manifest, also catches a table created outside dbt.
- **Alternatives**: parse `manifest.json` (misses tables not built by dbt, needs a build first); a dbt singular test (cannot read the contracts directory); a hard-coded list of names (rejected by FR-013).
- **Output rule**: messages hold `marts.<table>.<column>` and the reason only. Values are never selected: the check issues catalog queries only.

## R4. Role that runs the check, and the Phase 3 test it replaces

- **Decision**: connect as `owner`, the role the existing database tests already use for catalog reads. It sees every table in the database, so a table created outside dbt cannot hide. The check only queries `information_schema.columns`.
- **Reason**: a guard must see everything. The `dbt` role sees only what it owns or may use. The owner is not a new privilege: the existing tests already use it.
- **Replaces**: `test_no_ip_addr_column_past_staging` (Phase 3) scanned the whole database for the column `ip_addr`, hard-coded. Rule P1 does the same scan with the restricted names read from the contracts, so keeping both would test one thing twice. The old test is deleted in this phase.
- **Alternatives**: `dbt` role (misses tables it cannot use); `agent` (cannot see staging, misses future marts without default privileges); keeping both tests (redundant).

## R5. Repeatable red proof without touching a mart

- **Decision**: one pytest case opens a transaction as `owner` (the same connection that runs the check, so the uncommitted probe is visible to it), creates `marts.zz_privacy_probe (ip_addr inet)`, runs the check on the live catalog in the same transaction, asserts it fails naming the probe table and column, then rolls back. A baseline case asserts the check passes on the real marts. The other rules (column absent from its contract, table without contract) are tested by the same pure function with synthetic data, with no database.
- **Reason**: FR-016 asks for a repeatable proof that is not a lasting change. A rolled-back table is never committed and never seen by other sessions. The manual version of the checkpoint (edit `fct_listens.sql`, build, check, revert) is in the quickstart and is shown once for the owner.
- **Alternative**: only the manual proof: not repeatable in CI.

## R6. Lineage inside a contract

- **Decision**: state the upstream in the contract `description.usage` and in an ODCS `customProperties` entry `upstream`, listing the upstream product id. The linter must still pass; a probe task confirms the field is accepted before the four contracts are written (fallback: `description.usage` only).
- **Reason**: FR-009 asks for declared lineage; ODCS has no first-class upstream field in the v3.1 schema used by `spotify_streams`.
- **Alternatives**: `links` or `authoritativeDefinitions`: meant for external documentation, not product lineage.
- **Probe result (T003, 2026-12-10)**: PASS. A scratch copy of `spotify_streams.odcs.yaml` with a top-level `customProperties: [{property: upstream, value: spotify-streams}]` lints clean with `datacontract lint`. The four contracts use `customProperties` and also name the upstream in `description.usage`.

## R7. Contract and table match, with order

- **Decision**: new `tests/test_mart_contracts.py`, parametrized over the four new contracts, runs the description and one-valid-classification rules of `test_contract.py` and compares each contract to the live table by order and `physicalType` (`information_schema.columns.ordinal_position`, `data_type`), failing on a contract column that is missing, misplaced or of another type. A table column missing from the contract is the privacy check's P2, so each direction is tested once. The lint is not repeated: the `contract-lint` commit hook and `make pr-check` (which runs every hook) already lint every contract. The existing `test_contract.py` for `spotify_streams` stays as is.
- **Reason**: FR-010 asks for order, which the Phase 2 test does not check. A separate module avoids touching a passing test.
- **Alternative**: generalize `test_contract.py`: more diff and risk for no gain now.

## R8. Listens without content type

- **Decision**: no new test. `fct_listens.content_type` already has `not_null` (Phase 3), which fails the build on any listen with no track, episode or audiobook identifier. Every listen reaching the dimensions therefore has a type and joins to one row.
- **Reason**: a second test on the same condition would add nothing. The owner confirmed this on 2026-12-01.
- **Alternative**: a warn-only singular test that counts untyped listens: rejected as redundant.

## R9. Contract names and files

- **Decision**: contract ids and names `listens`, `listened-tracks` / `listened_tracks`, and so on, files `contracts/<name>.odcs.yaml`, `schema[0].name` and `physicalName` `marts.<table>`, `domain: listening`. Properties use PostgreSQL's own type spelling like `spotify_streams`. `listens` lists all columns of `fct_listens`, no restricted one, `conn_country` confidential.
- **Reason**: same convention as the existing contract; `physicalName` is what the privacy check uses to find the contract.

## Risks

| Risk | Effect | Mitigation |
| --- | --- | --- |
| The linter rejects `customProperties` | Lineage not machine-readable | Probe first, fall back to `description.usage` (R6) |
| `fct_listens` gains a column in the future | Contract and privacy check fail until the contract lists it | Intended: that is the guard working |
| Unit tests on the experimental adapter | Same limits as Phase 3 | Reuse the `format: sql` pattern of `_marts__unit_tests.yml` |
| Two mart tables with the same descriptive value rule drift | Inconsistent dimensions | One rule, one unit test per dimension |

## Baseline

Recorded 2026-12-10 before the first change was built (T001). The database held the 2,000-row sample (`raw.spotify_streams` = 2000, `marts.fct_listens` = 1936). `make dbt-build` was green with the three Phase 3 models. `make pr-check` took about 21 s at the Phase 3 checkpoint (`.claude/plans/implementation-plan.md`); it was not re-timed before the change.

## Sample counts

Sample database, counts only (T011). `make dbt-build`: 6 models, 30 tests, 5 unit tests, all green, including `assert_dimension_facts_match_fact`.

| Dimension | Rows | Distinct keys in `fct_listens` | Sum of `listens` | Listens of that type in `fct_listens` |
| --- | --- | --- | --- | --- |
| `dim_listened_tracks` | 480 | 480 | 1547 | 1547 (music) |
| `dim_listened_episodes` | 275 | 275 | 288 | 288 (podcast) |
| `dim_listened_audiobooks` | 10 | 10 | 101 | 101 (audiobook) |

Finding: a `format: sql` unit test compares `numeric` values as text, so the expected `hours_listened` is written with the same expression as the model (`5400000::bigint / 3600000.0`), not as a literal.

## Red proof

Sample database, names only (T021).

1. Scratch change: `null::inet as ip_addr` added to `dbt/models/marts/fct_listens.sql`. A full `dbt build` stops at the unit tests (they compare every column), so the model was built with the unit tests excluded.
2. `tests/test_privacy_marts.py` fails: `marts.fct_listens.ip_addr: restricted (P1)` and `marts.fct_listens.ip_addr: not in contract (P2)`. No value printed.
3. `git checkout dbt/models/marts/fct_listens.sql`, then `make dbt-build`: 41 of 41 green.
4. The check passes again (10 passed). `git status` shows no change under `dbt/models/` except the unit test file edited for this phase.

The automated version (rolled-back probe table with `ip_addr`) is `test_red_proof_restricted_column_in_a_probe_table`: P1 and P3 on `marts.zz_privacy_probe`, nothing left behind.

## Pull request check

`make pr-check` on the throwaway database (T027): 206 passed, 0 skipped, 23 s (SC-007). Owner database untouched (raw = 2000). `git diff origin/main -- sql/roles.sql` is empty (FR-020); the privilege tests of `tests/test_roles_db.py` passed in the same run.

## Skipped by owner decision

T022 (CI red proof with a temporary pull request, SC-006) was not run: it publishes a branch and waits for the owner's request.

## Real export

Counts only (T028, owner approved 2026-12-10). The real export (7,922 records) was loaded with `make load SOURCE=data`, `make dbt-build` ran: 6 models, 30 tests, 5 unit tests, 41 of 41 green. `fct_listens` has 7,910 rows (music 6,024, podcast 1,886, audiobook 0). Privacy and contract tests: 38 passed. No name, URI or other value was printed or written.

| Dimension | Rows | Sum of `listens` | Listens of that type in `fct_listens` |
| --- | --- | --- | --- |
| `dim_listened_tracks` | 2,576 | 6,024 | 6,024 |
| `dim_listened_episodes` | 1,103 | 1,886 | 1,886 |
| `dim_listened_audiobooks` | 0 | 0 | 0 |

Afterwards the database was put back to the 2,000-row sample (`make load SOURCE=sample_data`, then `make dbt-build`).
