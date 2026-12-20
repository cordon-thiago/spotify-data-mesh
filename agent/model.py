"""The model boundary: a small protocol so the provider can change in one file."""

import json
from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class ModelReply:
    text: str = ""
    tool_calls: list = field(default_factory=list)


class ModelClient(Protocol):
    def complete(self, system: str, messages: list, tools: list) -> ModelReply: ...

    def describe(self) -> dict:
        """Model id, upstream provider seen, SDK version and settings, for the report header."""
        ...


class ModelUnavailable(Exception):
    """The model cannot be used. The message is one line and never contains the key."""


OPENROUTER_URL = "https://openrouter.ai/api/v1"
MAX_TOKENS = 1024
TEMPERATURE = 0


def _sdk_version():
    import openai

    return openai.__version__


def _openai_client(api_key):
    from openai import OpenAI

    return OpenAI(base_url=OPENROUTER_URL, api_key=api_key, timeout=60, max_retries=1)


class OpenRouterClient:
    """ModelClient over OpenRouter's OpenAI-compatible API. No fallback to other upstream providers."""

    def __init__(self, api_key, model, client=None):
        self.model = model
        self._client = client or _openai_client(api_key)
        self._provider = None

    def complete(self, system, messages, tools):
        resp = self._client.chat.completions.create(
            model=self.model,
            messages=[{"role": "system", "content": system}, *messages],
            tools=tools,
            temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS,
            extra_body={"provider": {"allow_fallbacks": False}},
        )
        provider = getattr(resp, "provider", None) or (getattr(resp, "model_extra", None) or {}).get("provider")
        if provider:
            self._provider = provider
        msg = resp.choices[0].message
        calls = []
        for c in msg.tool_calls or []:
            try:
                args = json.loads(c.function.arguments or "{}")
            except ValueError:
                args = {}
            calls.append(ToolCall(c.id, c.function.name, args if isinstance(args, dict) else {}))
        return ModelReply(text=msg.content or "", tool_calls=calls)

    def describe(self):
        return {
            "model": self.model,
            "provider": self._provider or "unknown",
            "sdk": "openai " + _sdk_version(),
            "settings": {"temperature": TEMPERATURE, "max_tokens": MAX_TOKENS, "allow_fallbacks": False},
        }


def preflight(api_key, model, get=None):
    """Check the key and that the model exists and lists tool support. Raise ModelUnavailable on failure.

    `get(path, api_key)` returns (status, json) and is injectable for tests; the default uses the SDK's client.
    """
    get = get or _http_get
    try:
        status, _ = get("/key", api_key)
        if status != 200:
            raise ModelUnavailable("OpenRouter rejected the key (check OPENROUTER_API_KEY)")
        status, body = get("/models", api_key)
    except ModelUnavailable:
        raise
    except Exception:  # noqa: BLE001 - network failure; the text could echo a URL or header, so none is kept
        raise ModelUnavailable("OpenRouter is not reachable") from None
    if status != 200:
        raise ModelUnavailable("OpenRouter model list is not available")
    entry = next((m for m in body.get("data", []) if m.get("id") == model), None)
    if entry is None:
        raise ModelUnavailable("model not found on OpenRouter (check EVAL_MODEL)")
    if "tools" not in (entry.get("supported_parameters") or []):
        raise ModelUnavailable("model does not list tool calling support (choose another EVAL_MODEL)")


def _http_get(path, api_key):
    """GET through the SDK's own HTTP client. Return (status, json); an HTTP error status is returned, not raised."""
    from openai import APIStatusError

    try:
        return 200, _openai_client(api_key).get(path, cast_to=object)
    except APIStatusError as exc:
        return exc.status_code, {}
