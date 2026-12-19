"""In-process stand-ins for the compact Windows runner (Sprint 12 offline checks).

Nothing here starts a process, opens a socket or loads weights. The fake
answers the same OpenAI-style requests that agents.local_compact and
agents.compact_vision send, so the real CompactLocal, AgentCompact, Strands
Agent, engine and rescue code run unchanged around it.
"""
from __future__ import annotations

import json

from .compact_vision import CompactVision

COMMANDS = ("Combine the ingredients.", "Mix everything together.", "Stir the mixture.",
            "Keep mixing.", "Whisk until even.")
WET_PAN = dict(vessel="pan", ingredient="grated carrots and milk", appearance="milk pooling around orange shreds",
               view="clear", match="yes", liquid="pooling", look="wet", cue="no", problem="none")


def schema_of(request):
    return request["response_format"]["json_schema"]


def default_answer(name, request):
    """Schema-valid answers: stirring motion, one command per source, all supported, a wet pan."""
    if name == "motion":
        return json.dumps("stirring")
    fields = schema_of(request)["schema"]["properties"]
    if name == "compose":
        row = {"title": "Homemade pasta"}
        sources = [key for key in fields if key != "title"]
        for i, key in enumerate(sources):
            row[key] = "preparation" if "enum" in fields[key] else COMMANDS[i % len(COMMANDS)]
        return json.dumps(row, ensure_ascii=False)
    if name == "verify":
        return json.dumps({key: "yes" for key in fields})
    if name == "rescue":
        return json.dumps(WET_PAN)
    raise AssertionError(f"unexpected schema {name}")


class _Response:
    def __init__(self, payload, status=200):
        self.payload, self.status_code = payload, status

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx
            request = httpx.Request("POST", "http://127.0.0.1/v1/chat/completions")
            raise httpx.HTTPStatusError("fake runner error", request=request,
                                        response=httpx.Response(self.status_code, request=request))

    def json(self):
        return self.payload


class FakeRunner:
    """Stands in for CompactVision. ``answer(name, request)`` returns content, (content, finish) or raises."""

    def __init__(self, answer=default_answer):
        self.answer = answer
        self.requests: list[dict] = []
        self.timeouts: list = []
        self.closed = 0
        self.timeout = None
        self.client = self

    def get(self, url, **kwargs):  # pragma: no cover - only CompactVision.start calls it
        raise AssertionError("the fake runner is never started")

    def post(self, url, json=None, timeout=None):
        if url != "/v1/chat/completions":
            raise AssertionError(f"unexpected runner URL {url}")
        self.requests.append(json)
        self.timeouts.append(timeout)
        reply = self.answer(schema_of(json)["name"], json)
        if isinstance(reply, BaseException):
            raise reply
        if isinstance(reply, _Response):
            return reply
        content, finish = reply if isinstance(reply, tuple) else (reply, "stop")
        return _Response({"choices": [{"finish_reason": finish, "message": {"content": content}}]})

    # CompactVision.predict only uses self.client, so the real request and checks run.
    predict = CompactVision.predict

    def close(self):
        self.closed += 1

    def names(self):
        return [schema_of(r)["name"] for r in self.requests]


def http_error(status=503):
    return _Response({}, status)


class FakeOpen:
    """Replacement for agents.local_compact.open_model that registers cleanup like the real one."""

    def __init__(self, answer=default_answer, *, available=True):
        self.answer, self.available = answer, available
        self.calls: list[dict] = []
        self.runners: list[FakeRunner] = []

    def __call__(self, cfg, stack, *, startup_limit=None):
        from .local_compact import CompactLocal
        self.calls.append({"startup_limit": startup_limit})
        if not self.available:
            return None
        runner = FakeRunner(self.answer)
        self.runners.append(runner)
        stack.callback(runner.close)
        return CompactLocal(runner, cfg)

    def requests(self):
        return [name for runner in self.runners for name in runner.names()]
