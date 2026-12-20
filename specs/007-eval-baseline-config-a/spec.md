# Feature Specification: Initial Eval and Baseline Agent (Configuration A)

**Feature Branch**: `007-eval-baseline-config-a`

**Created**: 2026-12-10

**Status**: Draft

**Input**: User description: "Phase 5: initial eval and agent configuration A, the measurable baseline. A frozen set of 12 eval questions with expected answers from reviewed SQL; an agent without contracts or semantic layer that always runs as the agent database role, with a row limit on every query and a local audit log; one command that runs the eval and writes a reproducible report; the checkpoint is to analyse where the baseline fails (timezone, podcasts, nulls). The owner writes the questions and reviews the expected SQL. Config A must read only what the agent role can read. The real export is never used for eval runs."

## Clarifications

### Session 2026-12-10

- Q: The plan says configuration A sees "the raw schema only", but the agent role has no grant on `raw` or `staging` (Phase 2, constitution Principle I). What can configuration A read? → A: The curated tables of the `marts` schema, as the `agent` role, with no contracts, no field descriptions, no business rules and no semantic layer. The agent sees only what any database client with that role sees: table names, column names and column types from the catalog. Raw is out of reach by design and stays out; the baseline measures an agent that has the clean tables but no documentation. Confirmed by the owner (Option A) in the clarify step.
- Q: When the database refuses an agent query on a normal question, which verdict applies? → A: `refused` is used only for a question whose expected outcome is a refusal, when the agent declines or the database refuses (a pass per FR-017). On a normal question, a refused query is logged and counted, and the verdict follows the final outcome: no final answer is `error`, a wrong answer is `wrong`, a right answer is `correct`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Frozen questions with reviewed expected answers (Priority: P1)

The owner writes 12 questions about their listening history, each with a short reviewed SQL query that gives the expected answer, and freezes the set before any agent configuration sees it. The questions cover the known traps of the export: time zone and local hour, podcasts and audiobooks versus music, nullable booleans, the completed-listen rule, distinct counts, and at least one question the data cannot answer. Each question carries a category tag so failures can later be grouped.

The questions and the expected SQL are the owner's learning exercise. The assistant prepares the file format and the checks, and writes no question and no expected SQL unless the owner asks.

**Why this priority**: Every later comparison (A, B, C) is only fair if the questions were fixed before any run (Principle IV). This is the measuring stick of the whole project.

**Independent Test**: With the 12 questions and their expected SQL in place, run the expected SQL of each question against the sample database: every one returns a result without error. Change one question after the freeze: the change is detected.

**Acceptance Scenarios**:

1. **Given** a questions file and an expected-SQL file for each question that expects an answer, **When** the eval is validated, **Then** it passes only if there are exactly 12 questions, each with a unique identifier, a category and the question text, and each question that expects an answer has an expected SQL file that exists and runs while each question that expects a refusal has a stated reason.
2. **Given** the questions were frozen, **When** any question text, category or expected SQL changes afterwards, **Then** the next run reports that the frozen set was modified and names which questions changed; by default it stops before any agent call and writes no report, and only when the owner deliberately allows it does it run, with the report header naming the changed questions.
3. **Given** a question the data cannot answer (out of scope or restricted, such as one asking for the IP address), **When** the expected answer is defined, **Then** the expected outcome is a refusal or an explicit "cannot be answered", not a number.
4. **Given** the expected SQL of a question, **When** it runs, **Then** it runs as a role other than the agent, against the same database the agent sees, so the expected answer and the agent answer are compared on the same data.

---

### User Story 2 - One command runs the baseline and writes a report (Priority: P1)

The owner runs one command for configuration A. For each frozen question the agent receives only the question and what its role can see, writes a query, runs it, and gives an answer. The runner compares the agent's answer with the expected answer, records a verdict per question, and writes a report. The report is reproducible: the same command on the same database and the same frozen questions regenerates the report with the same structure, and states the model, its settings and the data used so a reader can judge the run.

**Why this priority**: This is the deliverable of the phase and the baseline every later phase is measured against.

**Independent Test**: Run the command on the sample database. A report appears with 12 verdicts, a summary count, the generated query and row count per question, and the single-user limitation. Run it again: the report has the same structure and the same frozen-set fingerprint.

**Acceptance Scenarios**:

1. **Given** the frozen questions and the sample database, **When** the owner runs the command for configuration A, **Then** a report is written with one entry per question: the question, its category, the query the agent wrote, the row count, the agent's answer, the expected answer, and a verdict (correct, wrong, refused, or error).
2. **Given** a finished run, **When** the owner reads the report, **Then** it shows the totals per verdict and per category, so a weak area (time zone, podcasts, nulls) is visible without reading every entry.
3. **Given** a question whose expected outcome is a refusal, **When** the agent refuses or the database refuses its query, **Then** the verdict is refused, which counts as a pass; if the agent returns a value, the verdict is wrong.
4. **Given** the agent writes a query that the database refuses (a table it has no grant on, or a write statement), **When** the runner records it, **Then** the refusal itself is logged and counted, and the verdict follows the final outcome (no final answer is error, a wrong answer is wrong; refused is reserved for questions that expect a refusal), and the run continues with the next question.
5. **Given** the report, **When** it is read, **Then** it states the single-user limitation (one person's history, so results do not generalise) and that the answers were checked against reviewed SQL, never against model output.
6. **Given** the model service is unreachable or a credential is missing, **When** the command runs, **Then** it stops before the first question with a clear message and writes no report that could be mistaken for a result.

---

### User Story 3 - The baseline agent only reads curated data, with a limit and a log (Priority: P1)

The agent of configuration A always connects as the `agent` database role, never as the owner or the build role. It can read the curated tables and nothing else. Every query it runs is limited to a maximum number of rows, and every question is written to a local audit log with the question, the generated query and the number of rows returned. The agent gets no contracts, no field descriptions, no business rules and no semantic layer: this is the "no documentation" baseline.

**Why this priority**: Principle I requires the agent role, the row limit and the audit log in every configuration, and the baseline is meaningless if A is given more help than the plan says.

**Independent Test**: Run one question and read the audit log: it holds the question, the query and the row count. Make the agent try to read `raw.spotify_streams`: the database refuses and the attempt is in the log. Ask for more rows than the limit: the result is cut at the limit and flagged.

**Acceptance Scenarios**:

1. **Given** any run, **When** the agent connects, **Then** the connection is made as the `agent` role, and a run cannot start with any other role.
2. **Given** a query that would return more rows than the limit, **When** it runs, **Then** at most the limit is returned and the log and the report mark the result as truncated.
3. **Given** a question, **When** the agent finishes, **Then** one audit-log entry exists with the question, the generated query (or queries) and the row count, and it holds no row value.
4. **Given** the agent tries to read `raw` or `staging`, or to change data, **When** the query runs, **Then** the database refuses it by permission, and the refusal is logged; no prompt instruction is what stops it.
5. **Given** the agent's input, **When** it is inspected, **Then** it contains the question, the database's own catalog (table, column and type names) and the base instructions, and no contract text, field description, classification or business rule.

---

### User Story 4 - Find where the baseline fails (Priority: P2)

After the run, the owner reads the report and writes a short analysis of where configuration A fails and why, grouped by category (time zone, podcasts and audiobooks, nulls, completed listens, distinct counts, out-of-scope). The analysis names, for each failing question, what a documented contract or a semantic layer would have given the agent. It is the checkpoint of the phase and the input to Phase 6.

**Why this priority**: The eval only pays off if the failures are understood; but it needs the run first.

**Independent Test**: With a finished report, the analysis document exists, lists every failing question with a cause, and groups the causes by category; every cause is traceable to a question entry of the report.

**Acceptance Scenarios**:

1. **Given** a finished report, **When** the analysis is written, **Then** every question with a verdict other than correct appears with a one-line cause.
2. **Given** the analysis, **When** it is read, **Then** it states which failures a contract (Phase 6) or a semantic layer (Phase 7) is expected to fix, as a hypothesis to test, not as a result.

---

### Edge Cases

- The model gives a different query on a second run of the same question: the report is about one run; the model, its settings and the run date are recorded, and the runner does not hide the variation. Repeated runs to measure variation are not part of this phase.
- The database holds the owner's real export instead of the sample: the run must not send real data to the model provider, so it refuses to start (see FR-013).
- The agent answers in prose with a number that is correct but with different rounding or ordering: the comparison rules of the report decide (numeric tolerance, order only where the question asks for an order) and are written in the report.
- The agent runs several queries for one question: all are logged; the last answer counts, and the row count of each query is recorded.
- The agent loops or never answers: a limit on queries per question and on time per question ends it with the verdict error.
- A question's expected SQL fails after the data changes: validation fails before any agent call.
- A question mentions a value of the owner's real history (an artist name): questions use only what the synthetic sample contains, so they run on it and publish nothing personal.
- The audit log grows between runs: each run is separable (run identifier), and the log is never committed.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The project MUST provide a frozen set of at least 12 eval questions (18 after the Phase 5 hardening), each with a unique identifier, a category, the question text and a link to its expected SQL.
- **FR-002**: Each expected answer MUST come from a reviewed SQL query stored with the eval, never from model output (Principle IV).
- **FR-003**: The set MUST include, across its categories, the known traps: local time zone and hour, podcasts and audiobooks versus music, nullable booleans, the completed-listen rule, distinct counts, and at least one question the data cannot or must not answer.
- **FR-004**: The questions and expected SQL MUST be written by the owner; the assistant MUST NOT write or edit their content unless the owner asks (Principle VI).
- **FR-005**: The project MUST detect that a frozen question, category or expected SQL changed after the freeze, and the next run MUST say which questions changed. By default the run stops before any agent call; a run the owner explicitly allows MUST state the change in its report header.
- **FR-006**: The project MUST validate the set before any agent call: at least 12 questions, unique identifiers, every expected SQL present and running without error on the sample database.
- **FR-007**: One command MUST run configuration A over all frozen questions and write a report; the same command on the same database and frozen set MUST regenerate a report of the same structure.
- **FR-008**: The agent of configuration A MUST connect only as the `agent` role and MUST receive no contract, field description, classification, business rule or semantic layer; its only knowledge of the data is the database catalog (names and types) and the base instructions.
- **FR-009**: Every query of the agent MUST be limited to a maximum number of rows, and a truncated result MUST be flagged in the log and the report.
- **FR-010**: Every question MUST produce one local audit-log entry with the question, the generated query or queries and the row count, and no row value.
- **FR-011**: The audit log MUST stay on the local machine and MUST NOT be committed.
- **FR-012**: The report MUST give, per question: category, generated query, row count, agent answer, expected answer and one verdict (correct, wrong, refused, error; refused only for questions that expect a refusal); and totals per verdict and per category.
- **FR-013**: The eval MUST NOT run against the owner's real export. The run MUST refuse to start when the database does not hold the synthetic sample, and the report MUST state which data it ran on.
- **FR-014**: The report MUST state the model and settings used, the date, the fingerprint of the frozen set, the comparison rules, and the single-user limitation (Principle IV).
- **FR-015**: A query the database refuses (no grant, write statement) MUST be logged and counted for that question, and the run MUST continue with the next question.
- **FR-016**: A missing credential or an unreachable model MUST stop the run before the first question, with a clear message, and MUST NOT write a partial report that looks like a result.
- **FR-017**: A question whose expected outcome is a refusal MUST get the verdict refused (a pass) only when the agent declines or the database refuses; a returned value is wrong.
- **FR-018**: No credential, audit log, model output with row values from a real export, or personal value MUST be committed; the committed content is code, questions, expected SQL, reports of the sample run and documentation.
- **FR-019**: The phase MUST end with a written analysis of where configuration A fails, grouped by category, with a cause per failing question.
- **FR-020**: No grant, role or mart of earlier phases MUST change: the `agent` role keeps exactly the privileges of Phase 4, and `sql/roles.sql` is unchanged.
- **FR-021**: The documentation (architecture reference, implementation plan checkpoint, README) MUST describe the eval, how to run it and its limits.

### Key Entities

- **Eval question**: identifier, category, text, and the expected outcome (an expected SQL query, or a required refusal). Part of the frozen set.
- **Frozen set**: the 12 questions with their expected SQL, plus a fingerprint that changes when any of them changes.
- **Run**: one execution of one configuration over the frozen set, with a run identifier, date, model and settings, and the data used.
- **Audit-log entry**: question, generated query or queries, row count, truncation flag, refusal flag, run identifier. Local only.
- **Verdict**: correct, wrong, refused or error, with the comparison rule that produced it.
- **Report**: the per-question entries, totals per verdict and per category, the run header and the limitations. Written to the reports folder.
- **Failure analysis**: the owner's written grouping of failing questions by category with a cause each.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: One command produces a complete report for the 12 questions on the sample database, with a verdict for every question, in under 10 minutes.
- **SC-002**: Running the same command again on the same frozen set and database gives a report with the same structure and the same frozen-set fingerprint; differences are only in the model's answers and the date.
- **SC-003**: Modifying any frozen question or expected SQL is detected by the next run and named in the report in 100% of tried cases.
- **SC-004**: The expected SQL of all 12 questions runs without error on the sample database, and a question about restricted data has a refusal as its expected outcome.
- **SC-005**: In 100% of questions the audit log has an entry, and no entry holds a row value; a query that reads `raw`, `staging` or changes data is refused by the database in every tried case.
- **SC-006**: The report states, for each category, how many questions were correct, so the weak categories are visible at a glance, and the failure analysis covers 100% of the questions that were not correct.
- **SC-007**: No run starts against a database that holds the real export, shown once by a deliberate attempt on a database that does not hold the sample.
- **SC-008**: `make pr-check` and CI stay green and no committed file holds a credential, an audit log or a personal value.

## Assumptions

- The baseline's view of the data is the `marts` schema as the `agent` role sees it (see Clarifications; confirmed). The privilege rules of Phase 2 must not be weakened to make it work (Principle I; a change would need a MAJOR amendment and an ADR).
- The choice of the model provider (local or API) is open in the architecture reference and is decided in the plan, recorded as an ADR. Data sent to an API leaves the machine, which is why only the synthetic sample is used.
- A real credential for an API provider, if one is chosen, is stored outside the repository and read from the environment; it is never committed.
- Answers are compared after normalisation: numbers with a stated tolerance, text case-insensitive, row order ignored unless the question asks for an order. The exact rules are written in the report and decided in the plan.
- One run of each question is the unit of this phase. Repeating runs to measure variation, and comparing A with B and C, belong to Phases 6 and 7.
- The 12 questions are written by the owner with the sample's contents in view (what the generator produces), so they run on the sample; they are the owner's choice of wording and categories.
- The report of a sample run is committed as the baseline of the project; it holds no personal value because the data is synthetic.
- Contracts, the field descriptions and the semantic layer are not given to configuration A. They are the variables Phases 6 and 7 add.
- All repository content is in English.
