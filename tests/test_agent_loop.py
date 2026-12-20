"""Tests for the configuration A loop with a scripted model and a fake gateway (no database, no network)."""

import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from fake_model import ScriptedModel

from agent import config_a
from agent.gateway import QueryResult
from agent.model import ModelReply, ModelUnavailable, OpenRouterClient, ToolCall, preflight

QUESTION = {"id": "q01", "text": "How many listens are in my history?"}
CATALOG = "marts.fct_listens(listen_id bigint, track_name text)"
REPO = Path(__file__).resolve().parents[1]


class FakeGateway:
    def __init__(self, results=None):
        self.results = list(results or [])
        self.calls, self.ends = [], []

    def execute(self, question_id, question, seq, sql):
        self.calls.append((question_id, question, seq, sql))
        return self.results.pop(0) if self.results else QueryResult(rows=[[42]], columns=["n"], row_count=1)

    def log_question_end(self, question_id, final_kind, queries):
        self.ends.append((question_id, final_kind, queries))


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def sql(i, text="select 1"):
    return ModelReply(tool_calls=[ToolCall(f"c{i}", "run_sql", {"sql": text})])


def final(kind="answer", rows=None):
    return ModelReply(
        tool_calls=[ToolCall("f", "final_answer", {"kind": kind, "rows": rows or [], "explanation": "e"})]
    )


def run(script, gateway=None, clock=None):
    model, gw = ScriptedModel(script), gateway or FakeGateway()
    return config_a.answer_question(model, gw, CATALOG, QUESTION, clock or Clock()), model, gw


def test_query_then_final_answer():
    out, _, gw = run([sql(1), final(rows=[[42]])])
    assert (out.final_kind, out.rows, out.queries, out.ended_by) == ("answer", [[42]], 1, "final_answer")
    assert gw.ends == [("q01", "answer", 1)] and gw.calls[0][1] == QUESTION["text"]


def test_ninth_query_ends_without_final_answer():
    out, _, _ = run([sql(i) for i in range(1, 10)])
    assert out.final_kind is None and out.queries == 8 and out.ended_by == "query_limit"


def test_question_time_limit():
    clock = Clock()

    class Slow(ScriptedModel):
        def complete(self, *a):
            clock.t += 130
            return super().complete(*a)

    out = config_a.answer_question(Slow([sql(1), sql(2)]), FakeGateway(), CATALOG, QUESTION, clock)
    assert out.final_kind is None and out.ended_by == "timeout"


def test_database_refusal_is_counted_and_passed_back_without_values():
    refused = QueryResult(refused={"sqlstate": "42501", "kind": "insufficient_privilege"})
    out, model, _ = run([sql(1, "select * from raw.spotify_streams"), final("cannot_answer")], FakeGateway([refused]))
    assert out.db_refusals == 1 and out.final_kind == "cannot_answer"
    last_tool = [m for m in model.calls[1][1] if m["role"] == "tool"][0]
    assert last_tool["content"] == '{"refused": "insufficient_privilege"}'


def test_text_without_tool_call_gets_one_reminder_then_ends():
    out, model, _ = run([ModelReply(text="42"), ModelReply(text="really 42")])
    assert out.final_kind is None and out.ended_by == "no_tool_call"
    assert model.calls[1][1][-1]["content"] == config_a.REMINDER


def test_reminder_can_lead_to_an_answer():
    out, _, _ = run([ModelReply(text="hmm"), final(rows=[[1]])])
    assert out.final_kind == "answer"


def test_model_failure_ends_only_this_question():
    class Boom:
        def complete(self, *a):
            raise RuntimeError("secret detail")

    out = config_a.answer_question(Boom(), FakeGateway(), CATALOG, QUESTION, Clock())
    assert out.ended_by == "model_error" and out.final_kind is None


def test_model_input_has_instructions_catalog_question_and_no_documentation():
    _, model, _ = run([final()])
    system, messages = model.calls[0]
    assert config_a.BASE_INSTRUCTIONS in system and CATALOG in system
    assert messages[0]["content"] == QUESTION["text"]
    sent = system + messages[0]["content"]
    descriptions = []
    for path in list((REPO / "contracts").glob("*.odcs.yaml")) + list((REPO / "dbt/models").rglob("*.yml")):
        descriptions += re.findall(r"description:\s*[\"']?([^\n\"']{25,})", path.read_text(encoding="utf-8"))
    assert descriptions, "expected descriptions to compare against"
    assert not [d for d in descriptions if d.strip() in sent]


def test_final_answer_with_bad_kind_is_not_accepted():
    bad = ModelReply(tool_calls=[ToolCall("f", "final_answer", {"kind": "maybe"})])
    out, _, _ = run([bad, final(rows=[[1]])])
    assert out.final_kind == "answer"


# ---- preflight and OpenRouter client (HTTP layer and SDK replaced; no network) ----

KEY = "sk-test-not-a-real-key"


def fake_get(key_status=200, models=None, status=200, boom=False):
    def get(path, api_key):
        if boom:
            raise OSError(f"connection to {api_key} failed")
        if path == "/key":
            return key_status, {}
        return status, {"data": models if models is not None else []}

    return get


GOOD_MODEL = [{"id": "vendor/model", "supported_parameters": ["tools", "temperature"]}]


def test_preflight_passes_for_a_model_with_tools():
    preflight(KEY, "vendor/model", get=fake_get(models=GOOD_MODEL))


@pytest.mark.parametrize(
    "get,fragment",
    [
        (fake_get(key_status=401), "rejected the key"),
        (fake_get(models=[]), "model not found"),
        (fake_get(models=[{"id": "vendor/model", "supported_parameters": ["temperature"]}]), "tool calling"),
        (fake_get(boom=True), "not reachable"),
        (fake_get(status=500, models=GOOD_MODEL), "not available"),
    ],
)
def test_preflight_failures_are_one_line_without_the_key(get, fragment):
    with pytest.raises(ModelUnavailable) as err:
        preflight(KEY, "vendor/model", get=get)
    text = str(err.value)
    assert fragment in text and KEY not in text and "\n" not in text


def test_openrouter_client_parses_tool_calls_and_provider():
    seen = {}

    def create(**kwargs):
        seen.update(kwargs)
        call = SimpleNamespace(id="c1", function=SimpleNamespace(name="run_sql", arguments='{"sql": "select 1"}'))
        return SimpleNamespace(
            provider="UpstreamCo", choices=[SimpleNamespace(message=SimpleNamespace(content=None, tool_calls=[call]))]
        )

    sdk = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    client = OpenRouterClient(KEY, "vendor/model", client=sdk)
    reply = client.complete("sys", [{"role": "user", "content": "q"}], config_a.TOOLS)
    assert reply.tool_calls[0].arguments == {"sql": "select 1"}
    assert seen["temperature"] == 0 and seen["max_tokens"] == 1024
    assert seen["extra_body"] == {"provider": {"allow_fallbacks": False}}
    assert seen["messages"][0] == {"role": "system", "content": "sys"}
    d = client.describe()
    assert d["provider"] == "UpstreamCo" and d["model"] == "vendor/model" and KEY not in str(d)
