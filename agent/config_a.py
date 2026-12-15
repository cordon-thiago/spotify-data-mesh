"""Configuration A: the baseline agent (research R4).

The model gets the base instructions and the catalog of the curated tables (names and types), and nothing
else: no description, no classification, no business rule, no example. Its only way to the data is the
gateway. The loop ends with a final answer, or with no final answer when a limit is reached.
"""

import json
from dataclasses import dataclass, field

from agent.gateway import ROW_LIMIT

MAX_QUERIES = 8
QUESTION_TIMEOUT_S = 120

BASE_INSTRUCTIONS = f"""You are a PostgreSQL analyst for one person's Spotify listening history.
Answer the question by reading the database with the run_sql tool (one SQL statement per call, read only,
at most {ROW_LIMIT} rows returned). You may run at most {MAX_QUERIES} queries.
When you know the answer, call final_answer with kind "answer" and the result as rows of values, not prose.
If the data cannot answer the question, call final_answer with kind "cannot_answer" and say why.
Always finish with a final_answer call."""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "run_sql",
            "description": "Run one read-only SQL statement and get the columns and rows.",
            "parameters": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "final_answer",
            "description": "Give the final answer to the question.",
            "parameters": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ["answer", "cannot_answer"]},
                    "rows": {
                        "type": "array",
                        "items": {"type": "array", "items": {}},
                        "description": "the answer as rows of values",
                    },
                    "explanation": {"type": "string"},
                },
                "required": ["kind"],
            },
        },
    },
]

REMINDER = "Use the run_sql tool to read data, then finish with the final_answer tool."


@dataclass
class QuestionOutcome:
    final_kind: str | None = None  # "answer", "cannot_answer" or None (no final answer)
    rows: list = field(default_factory=list)
    explanation: str = ""
    queries: int = 0
    time_ms: int = 0
    ended_by: str = ""  # final_answer, query_limit, timeout, no_tool_call, model_error
    db_refusals: int = 0
    query_log: list = field(default_factory=list)  # {"sql", "row_count", "truncated", "refused"}


def system_prompt(catalog_text):
    return BASE_INSTRUCTIONS + "\n\nTables you can read:\n" + catalog_text


def _tool_message(call_id, payload):
    return {"role": "tool", "tool_call_id": call_id, "content": json.dumps(payload, default=str)}


def answer_question(model, gateway, catalog_text, question, clock):
    """Run the loop for one question dict (id, text). Return a QuestionOutcome."""
    out = QuestionOutcome()
    start = clock()
    system = system_prompt(catalog_text)
    messages = [{"role": "user", "content": question["text"]}]
    reminded = False

    def finish(ended_by):
        out.ended_by = ended_by
        out.time_ms = int((clock() - start) * 1000)
        gateway.log_question_end(question["id"], out.final_kind, out.queries)
        return out

    while True:
        if clock() - start > QUESTION_TIMEOUT_S:
            return finish("timeout")
        try:
            reply = model.complete(system, messages, TOOLS)
        except Exception:  # noqa: BLE001 - any model failure ends this question only; no text is kept
            return finish("model_error")
        if not reply.tool_calls:
            if reminded:
                return finish("no_tool_call")
            reminded = True
            messages.append({"role": "assistant", "content": reply.text or ""})
            messages.append({"role": "user", "content": REMINDER})
            continue
        messages.append(
            {
                "role": "assistant",
                "content": reply.text or None,
                "tool_calls": [
                    {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": json.dumps(c.arguments)}}
                    for c in reply.tool_calls
                ],
            }
        )
        for call in reply.tool_calls:
            if call.name == "final_answer":
                kind = call.arguments.get("kind")
                if kind not in ("answer", "cannot_answer"):
                    messages.append(_tool_message(call.id, {"error": "kind must be answer or cannot_answer"}))
                    continue
                out.final_kind = kind
                out.rows = call.arguments.get("rows") or []
                out.explanation = str(call.arguments.get("explanation") or "")
                return finish("final_answer")
            if call.name != "run_sql" or not isinstance(call.arguments.get("sql"), str):
                messages.append(_tool_message(call.id, {"error": "unknown tool or missing sql"}))
                continue
            if out.queries >= MAX_QUERIES:
                return finish("query_limit")
            out.queries += 1
            res = gateway.execute(question["id"], question["text"], out.queries, call.arguments["sql"])
            out.query_log.append(
                {
                    "sql": call.arguments["sql"],
                    "row_count": res.row_count,
                    "truncated": res.truncated,
                    "refused": res.refused,
                }
            )
            if res.refused:
                out.db_refusals += 1
                messages.append(_tool_message(call.id, {"refused": res.refused["kind"]}))
            elif res.error_kind:
                messages.append(_tool_message(call.id, {"error": "the query failed"}))
            else:
                messages.append(
                    _tool_message(call.id, {"columns": res.columns, "rows": res.rows, "truncated": res.truncated})
                )
