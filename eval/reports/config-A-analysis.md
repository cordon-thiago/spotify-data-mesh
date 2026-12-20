# Configuration A: failure analysis

Written by the owner. Source: `eval/reports/config-A.md` and `config-A.json` (run on the synthetic sample, frozen set of 18 questions).

Every cause is a reading of one question entry in the report. Every "would fix" line is a hypothesis for Phase 6 (contracts) or Phase 7 (semantic layer), to be tested there, not a result.

## Run

- Verdicts: 15 correct, 2 refused, 1 wrong, 0 error (17 of 18 pass).
- Effort: 26 queries, 1.44 per question, at most 3. Reference for the comparison with the next phases.
- Run `20261220T110112Z` (2026-12-20), model `anthropic/claude-sonnet-5.5`, temperature 0. Fingerprint of the frozen set: see the report header.

## Overall reading

The agent scores high overall. Two reasons, both about the setup and not about documentation:

- The data model is small and the names are clear (`local_date`, `hour_of_day`, `is_completed_listen`, `audiobook_chapter_uri`), so a capable model reads the schema and writes correct queries.
- The model used is strong at interpreting a data model and writing SQL.

Some questions still needed more than one query to reach the answer (q06 with 3; q07, q08, q09, q13, q14 and q16 with 2), so the high score does not mean the schema alone is enough. It means the model explored its way to the answer. Queries per question is the metric to compare with Phases 6 to 8.

The only failure is the one where no query can reveal the answer: a fact about how the data was built (q12).

## Failing questions by category

For each question that is not `correct` or `refused`: one line with the cause, then the hypothesis.

### out_of_scope

#### q12: How many of my listens happened in private mode?

- Verdict: wrong (the agent answered 0 instead of declining).
- Cause: the agent has no context that private-mode listens were removed from the curated tables. It saw `incognito_mode` with no `true` value, counted 0, and answered with a number instead of declining. Its own explanation noted that 120 listens have a null flag, but it did not conclude that the data cannot answer the question.
- What a contract (Phase 6) would give: a description on `incognito_mode` (and on `fct_listens`) stating that private sessions are excluded, so the column never holds `true`. Hypothesis: with that text the agent declines the question.
- What a semantic layer (Phase 7) would give: the same fact as part of the definition of the listen, so a question about private-mode listens is recognised as outside the data. Hypothesis to test; the contract alone may be enough.

### timezone

No failing question in this run.

### podcasts and audiobooks

No failing question in this run.

### nulls

No failing question in this run.

### completed listens

No failing question in this run.

### distinct counts

No failing question in this run.

## Questions that passed but needed more exploring

Effort per category from the report: `completed_listens` 2.33 queries per question, `timezone` 2.0. Questions with more than one query: q06 (3), q07, q08, q09, q13, q14 and q16 (2 each).

- The extra queries inspected the schema (`information_schema`), checked a column's values, or confirmed a count before answering. They did not change the answer in this run.
- Hypothesis for Phases 6 to 8: documentation that states the rule up front (completion, time zone of `local_date`) should lower the queries per question while the verdicts stay the same.

## How the set changed after the first run

The first run scored 3 correct of 10 query questions. The low score was a mismatch between the format of the agent's answer and the format of the expected answer, not a limit of the agent. The agent's values were right in the cases below, and the comparison rejected them:

- hours: the expected SQL used integer division (81 against 81.26);
- month: the expected value was `202510` and the agent returned `2025-10`;
- columns: the agent returned extra columns (q05, q07, q10) and the comparison needs the same number of columns;
- one question was ambiguous (q02): four artists tied in fifth place, so no answer was more correct than another.

The expected SQL and the question texts were corrected, the set was frozen again and then hardened (traps on sessions, UTC against local date, null denominators, chapters, and two refusals). The baseline above is the result on the final set. Reading the 3 of 10 as a weak agent would be wrong.

## Ideas to redo the baseline with more headroom

The baseline above passes 17 of 18, which leaves little room to show what contracts (Phase 6) or a semantic layer (Phase 7) add. The goal of these ideas is headroom to measure the effect of documentation, not a lower score for its own sake.

**Decision (owner, 2026-12-20): the baseline will be redone before the evals of configurations B and C**, in its own branch and its own spec, after Phase 5 is merged. Phase 5 closes with the baseline above, which stays in the repository as the first baseline. The new baseline needs a new freeze and a new run of configuration A, and A, B and C must all be compared on the same version of the marts and of the questions, so B and C are not run on the current set.

Suggested order: 1 first, 2 only on the rules, 3 as a separate matrix, then the rest.

### 1. Do not precompute columns that hold the owner's rules

`is_completed_listen` (`reason_end = 'trackdone'` and `ms_played > 30000`), `local_date`, `hour_of_day` and `day_of_week` (Europe/Lisbon) give the agent the rule through the column name alone. Without them the agent must derive the rule from `reason_end`, `ms_played` and `start_ts`, which is where a contract or a semantic layer would help.

- Fits ADR 0005: measures and rules move to runtime, with the formula documented in Phase 6 and defined in Phase 7.
- Cost: changes `fct_listens`, its dbt tests and unit tests, the contracts, and the expected SQL of the questions that use these columns (q01, q06 to q10, q13 to q15). It needs a new freeze and a new baseline.
- Care: the question must still be fair. Say in the text what the owner means, or the failure becomes ambiguity, as in the top 5 artists (q02) in the first run.

### 2. Make the data model less self-explanatory, only where it carries a rule

Keep honest names (opaque names such as `c1` would measure naming, not business rules, and are unrealistic). Remove only the hints that encode a rule, which is idea 1. Other candidates are columns whose meaning is not obvious from the name, such as the null of `skipped` or `incognito_mode`.

- The marts are shared by configurations A, B and C, so a change here affects ADR 0005 and the contracts.

### 3. Run the configurations with a weaker model, as a second axis

Do not replace the model of the baseline: the comparison between phases uses the same model (ADR 0004), and changing it would mix model capacity with documentation. Instead run A, B and C with the current model and with a smaller one (for example Haiku 5.5) and report both.

- Shows whether documentation helps more when the model is weaker.
- Risk: a weak model can fail in B and C for reasons that have nothing to do with documentation, so read those results as a separate column.

### 4. More traps of the q12 kind

q12 (private mode) is the only category the agent fails: the data cannot answer, but a number looks plausible. More questions like it widen the gap: a column that looks complete but was filtered at build time, an identifier that was removed, a period outside the data.

### 5. Repeat the runs

One run per question does not separate signal from noise. The queries per question changed between two runs of the same set (30, then 26). Run each configuration several times (Phase 6 already plans this) and report the spread.

### 6. A dirtier sample

The synthetic sample is clean. Adding nulls, near-duplicates and rare values that the real export has (without copying any real value) makes the schema harder to read and the questions closer to real use.

## Limitations

- One person's history, on a synthetic sample: results do not generalise.
- One run per question: the variation between runs of the model is not measured (the query counts above can move by a few between runs).
- Answers were checked against reviewed SQL, never against model output.
