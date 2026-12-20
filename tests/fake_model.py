"""A scripted model for tests: no network, no key."""

from agent.model import ModelReply


class ScriptedModel:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []  # one entry per complete(): (system, messages copy)

    def complete(self, system, messages, tools):
        self.calls.append((system, list(messages)))
        if not self.script:
            raise AssertionError("scripted model ran out of replies")
        reply = self.script.pop(0)
        assert isinstance(reply, ModelReply)
        return reply

    def describe(self):
        return {"model": "scripted", "provider": "none", "sdk": "none", "settings": {}}
