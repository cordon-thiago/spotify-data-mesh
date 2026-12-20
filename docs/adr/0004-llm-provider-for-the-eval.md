# ADR 0004: LLM access for the eval: OpenRouter on synthetic data

- **Status**: Accepted (provider and model chosen by the owner)
- **Date**: 2026-12-11
- **Deciders**: Project owner

## Context

Configuration A (Phase 5), and later B and C, need a language model. The constitution asks for an ADR on "LLM local vs API". Whatever the agent reads is sent to the provider, which is why the agent role is restricted and every query is logged (Principle I). Details: [specs/007-eval-baseline-config-a/](../../specs/007-eval-baseline-config-a/).

## Decision

Use OpenRouter through its OpenAI-compatible API (the `openai` Python SDK with the OpenRouter base URL), tool use with two tools (`run_sql`, `final_answer`). The model is the setting `EVAL_MODEL` (an OpenRouter slug, no default in code). The owner chose `anthropic/claude-sonnet-5.5` for the Phase 5 baseline and keeps the same model for configurations A, B and C, so a difference between them comes from the documentation and not from the model. The settings are `temperature` 0, and fallback to other upstream providers is switched off. Only the synthetic sample is ever used for eval runs; the runner refuses to start on any other data. The key is read from `OPENROUTER_API_KEY` in `.env` (ignored by git). The model id, the upstream provider that answered, the SDK version and the settings are written in every report. The call sits behind a `ModelClient` protocol, so the provider can be replaced in one file.

## Alternatives considered

| Option | Why not chosen |
| --- | --- |
| Local model (Ollama) | Private and free, but a weaker SQL writer on this machine, so the baseline would measure the model more than the missing documentation; more setup, slower. Kept as a possible extra column in Phase 8. |
| Anthropic API directly | One fewer hop, but one vendor and one key per vendor; OpenRouter lets later phases change the model with one setting. |
| Real export through the API | Sends personal listening history to a third party; rejected by Principle V and Principle I. |

## Consequences

- A paid OpenRouter key is needed for `make eval`; CI never calls the model (tests use a scripted fake).
- OpenRouter adds a middleman that sees the same data as the model provider; same rule: synthetic data only.
- Results are not bit-for-bit repeatable, and the upstream provider behind a model slug can change; the report states the settings and that one run is the unit, and variation is left to Phase 6 (several runs).
- Questions, catalog names and up to 100 result rows per query leave the machine; this is acceptable only because the data is synthetic, and the sample guard makes that mechanical.
- Evaluating on real data would need a new ADR.
