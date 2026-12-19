"""Offline tests for the Strands adapters (Ollama and disconnected Bedrock).

These exercise the real Strands Agent, Strands OllamaModel request formatting
and pydantic schemas, with the network replaced by in-process fakes. They are
skipped when Strands is not installed (for example in the stdlib-only root venv).
"""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import core
from agents import engine, ollama_local, rescue
from agents.tests.helpers import (ASSESS, COMPOSE, HALWA_STEP, OBSERVE, VERIFY, WET, jpeg, observations, photo,
                                  write_frames)

try:
    import ollama
    import strands  # noqa: F401
    from strands.models.model import Model
    from agents import bedrock, local_pipeline, pipeline
    from agents.strands_provider import StrandsProvider
except ImportError:  # pragma: no cover
    Model = object
    HAVE_STRANDS = False
else:
    HAVE_STRANDS = True

REPLIES = {"ObserveOutput": OBSERVE, "ComposeOutput": COMPOSE, "VerifyOutput": VERIFY, "AssessOutput": ASSESS}
STEP = {"instruction": "Add milk and stir.", "cue": "A spatula trail stays open."}
CFG = {"host": "http://127.0.0.1:11434", "model_id": "qwen3-vl:2b", "mode": "native", "num_ctx": 8192,
       "timeout": 30, "max_frames": 6, "think": False}


class ToolCallingModel(Model):
    """Fake Strands model that answers by calling the structured output tool."""

    def __init__(self, replies=None, broken=False):
        self.replies = replies or REPLIES
        self.broken = broken
        self.requests = []

    def get_config(self):
        return {}

    def update_config(self, **kwargs):
        pass

    async def structured_output(self, output_model, prompt, system_prompt=None, **kwargs):
        raise NotImplementedError
        yield  # pragma: no cover

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs):
        self.requests.append({"messages": messages, "tools": tool_specs, "system": system_prompt})
        name = tool_specs[0]["name"]
        body = {"wrong": "shape"} if self.broken else self.replies[name]
        yield {"messageStart": {"role": "assistant"}}
        yield {"contentBlockStart": {"start": {"toolUse": {"name": name, "toolUseId": f"t{len(self.requests)}"}}}}
        yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps(body)}}}}
        yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "tool_use"}}


class FakeAsyncOllama:
    """Stands in for ollama.AsyncClient inside Strands OllamaModel."""
    instances = []

    def __init__(self, host=None, **kwargs):
        self.host, self.kwargs, self.requests = host, kwargs, []
        FakeAsyncOllama.instances.append(self)

    stream_chunks = None  # plain-text streaming reply: list of text pieces
    done_reason = "stop"
    delay = 0.0

    async def chat(self, **request):
        self.requests.append(request)
        if self.delay:
            import asyncio
            await asyncio.sleep(self.delay)
        if "format" not in request:
            return self._stream(list(self.stream_chunks or [WET["text"]]))
        title = request["format"]["title"]
        return SimpleNamespace(message=SimpleNamespace(content=json.dumps(REPLIES[title])))

    async def _stream(self, pieces):
        for i, piece in enumerate(pieces):
            last = i == len(pieces) - 1
            yield SimpleNamespace(
                message=SimpleNamespace(content=piece, thinking=None, tool_calls=None),
                done_reason=self.done_reason if last else None,
                prompt_eval_count=10, eval_count=5, total_duration=1_000_000)


class FakeShowClient:
    def __init__(self, capabilities=("completion", "vision"), extra=None, error=None):
        self.capabilities, self.extra, self.error, self.calls = list(capabilities), extra or {}, error, []

    def show(self, model):
        self.calls.append(model)
        if self.error:
            raise self.error
        return SimpleNamespace(capabilities=self.capabilities, model_extra=self.extra)

    def pull(self, *args, **kwargs):  # must never be used
        raise AssertionError("pull must not be called")


@unittest.skipUnless(HAVE_STRANDS, "strands-agents not installed")
class StrandsAgentModeTests(unittest.TestCase):
    def test_agent_structured_output_through_real_strands_agent(self):
        model = ToolCallingModel()
        provider = StrandsProvider(lambda role: model, mode="agent", max_tokens={"assess": 500})
        result = engine.assess_with(STEP, jpeg(filler=b"pan"), provider)
        self.assertEqual(result["decision"], "continue")
        request = model.requests[0]
        self.assertEqual(request["system"], engine.SYSTEM["assess"])
        self.assertEqual([t["name"] for t in request["tools"]], ["AssessOutput"])  # no other tools offered
        blocks = request["messages"][0]["content"]
        self.assertEqual(blocks[-1]["image"]["source"]["bytes"], jpeg(filler=b"pan"))

    def test_full_recipe_via_agent_mode(self):
        model = ToolCallingModel()
        with tempfile.TemporaryDirectory() as folder:
            obs = observations()
            write_frames(Path(folder), obs)
            recipe = pipeline.build_recipe(obs, Path(folder), provider=StrandsProvider(lambda r: model))
        core.validate(recipe, obs)
        self.assertEqual(len(model.requests), 3)

    def test_invalid_structured_output_is_bounded_and_abstains(self):
        model = ToolCallingModel(broken=True)
        provider = StrandsProvider(lambda role: model, mode="agent")
        with self.assertRaises(ValueError):
            provider("assess", "s", [{"text": "x"}])
        self.assertLessEqual(len(model.requests), 2)  # one answer plus at most one repair
        self.assertEqual(engine.assess_with(STEP, jpeg(), provider)["decision"], "uncertain")

    def test_unavailable_model_raises_runtime_error(self):
        class Down(ToolCallingModel):
            async def stream(self, *args, **kwargs):
                raise ConnectionError("refused")
                yield  # pragma: no cover

        with self.assertRaises(RuntimeError):
            engine.assess_with(STEP, jpeg(), StrandsProvider(lambda role: Down()))


@unittest.skipUnless(HAVE_STRANDS, "strands-agents not installed")
class OllamaAdapterTests(unittest.TestCase):
    def setUp(self):
        FakeAsyncOllama.instances = []
        patcher = patch("strands.models.ollama.ollama.AsyncClient", FakeAsyncOllama)
        patcher.start()
        self.addCleanup(patcher.stop)

    def provider(self, **cfg):
        return ollama_local.provider({**CFG, **cfg}, client=FakeShowClient())

    def test_native_request_shape(self):
        result = engine.assess_with(STEP, jpeg(filler=b"pan"), self.provider())
        self.assertEqual(result["decision"], "continue")
        client = FakeAsyncOllama.instances[0]
        self.assertEqual(client.host, "http://127.0.0.1:11434")
        self.assertEqual(client.kwargs, {"trust_env": False, "follow_redirects": False, "timeout": 30})
        request = client.requests[0]
        self.assertEqual(request["model"], "qwen3-vl:2b")
        self.assertEqual(request["format"]["title"], "AssessOutput")
        self.assertFalse(request["stream"])
        self.assertIs(request["think"], False)
        self.assertEqual(request["options"]["num_predict"], ollama_local.MAX_TOKENS["assess"])
        self.assertEqual(request["options"]["num_ctx"], 8192)
        images = [img for m in request["messages"] for img in m.get("images", [])]
        self.assertEqual(images, [jpeg(filler=b"pan")])

    def test_full_local_recipe(self):
        with tempfile.TemporaryDirectory() as folder:
            obs = observations()
            write_frames(Path(folder), obs)
            recipe = local_pipeline.build_recipe(obs, Path(folder), provider=self.provider())
        core.validate(recipe, obs)
        titles = [r["format"]["title"] for c in FakeAsyncOllama.instances for r in c.requests]
        self.assertEqual(titles, ["ObserveOutput", "ComposeOutput", "VerifyOutput"])

    def test_think_not_sent_unless_configured(self):
        local_pipeline.assess(STEP, photo(), provider=self.provider(think=None))
        self.assertNotIn("think", FakeAsyncOllama.instances[0].requests[0])

    def test_rescue_request_is_one_small_plain_text_stream(self):
        result = local_pipeline.assess(HALWA_STEP, photo(), provider=self.provider())
        self.assertEqual(result["decision"], "continue")
        self.assertEqual(len(FakeAsyncOllama.instances), 1)
        request = FakeAsyncOllama.instances[0].requests[0]
        self.assertNotIn("format", request)  # no JSON grammar
        self.assertTrue(request["stream"])
        self.assertEqual(request["tools"], [])
        self.assertEqual(request["options"]["num_predict"], ollama_local.MAX_TOKENS["rescue"])
        self.assertEqual(request["options"]["num_ctx"], 4096)
        images = [img for m in request["messages"] for img in m.get("images", [])]
        self.assertEqual(len(images), 1)
        prompt = [m["content"] for m in request["messages"] if m.get("content")]
        self.assertEqual(prompt[0], rescue.SYSTEM)

    def test_rescue_truncated_stream_is_distrusted(self):
        FakeAsyncOllama.stream_chunks = [WET["text"].rsplit("\n", 2)[0] + "\nSEEN: Grated carr"]
        FakeAsyncOllama.done_reason = "length"
        self.addCleanup(setattr, FakeAsyncOllama, "stream_chunks", None)
        self.addCleanup(setattr, FakeAsyncOllama, "done_reason", "stop")
        result = local_pipeline.assess(HALWA_STEP, photo(), provider=self.provider())
        self.assertEqual(result["decision"], "uncertain")  # SEEN line was cut, so no evidence

    def test_rescue_empty_stream_abstains(self):
        FakeAsyncOllama.stream_chunks = [""]
        self.addCleanup(setattr, FakeAsyncOllama, "stream_chunks", None)
        result = local_pipeline.assess(HALWA_STEP, photo(), provider=self.provider())
        self.assertEqual(result["decision"], "uncertain")

    def test_deadline_stops_a_slow_model(self):
        FakeAsyncOllama.delay = 5
        self.addCleanup(setattr, FakeAsyncOllama, "delay", 0.0)
        provider = ollama_local.provider(CFG, client=FakeShowClient(), deadline=None)
        provider.deadline = 0.2
        started = time.monotonic()
        with self.assertRaises(RuntimeError):
            local_pipeline.assess(HALWA_STEP, photo(), provider=provider)
        self.assertLess(time.monotonic() - started, 3)
        with self.assertRaises(RuntimeError):
            engine.assess_with(STEP, jpeg(), provider)  # structured path, same deadline

    def test_timing_log_has_no_content(self):
        with self.assertLogs("agents.strands_provider", level="INFO") as logs:
            local_pipeline.assess(HALWA_STEP, photo(), provider=self.provider())
        line = "\n".join(logs.output)
        self.assertIn("role=rescue outcome=ok elapsed=", line)
        self.assertNotIn("carrot", line.lower())

    def test_malformed_json_from_local_model(self):
        class Garbage(FakeAsyncOllama):
            async def chat(self, **request):
                return SimpleNamespace(message=SimpleNamespace(content="{not json"))

        with patch("strands.models.ollama.ollama.AsyncClient", Garbage):
            with self.assertRaises(ValueError):
                self.provider()("assess", "s", [{"text": "x"}])
            with self.assertRaises(ValueError):  # truncated JSON in a recipe role
                local_pipeline.build_recipe(observations(), Path("."), provider=self.provider())

    def test_missing_model_fails_clearly_without_download(self):
        client = FakeShowClient(error=ollama.ResponseError("model not found", 404))
        provider = ollama_local.provider(CFG, client=client)
        with self.assertRaises(RuntimeError) as ctx:
            local_pipeline.assess(STEP, photo(), provider=provider)
        self.assertIn("ollama pull qwen3-vl:2b", str(ctx.exception))
        self.assertEqual(FakeAsyncOllama.instances, [])  # no inference attempted

    def test_text_only_or_remote_models_refused(self):
        for client in (FakeShowClient(capabilities=["completion"]),
                       FakeShowClient(extra={"remote_host": "https://ollama.com:443"})):
            with self.subTest(client=client), self.assertRaises(RuntimeError):
                local_pipeline.assess(STEP, photo(), provider=ollama_local.provider(CFG, client=client))

    def test_server_not_running(self):
        # Port 9 (discard) has no listener on a normal machine; the attempt stays on loopback.
        with self.assertRaises(RuntimeError) as ctx:
            ollama_local.preflight({**CFG, "host": "http://127.0.0.1:9", "timeout": 5})
        self.assertIn("not reachable", str(ctx.exception))


class LoopbackTests(unittest.TestCase):
    def test_accepted_hosts(self):
        for raw, expected in [(None, "http://127.0.0.1:11434"), ("localhost:11434", "http://127.0.0.1:11434"),
                              ("http://127.0.0.1:8080/", "http://127.0.0.1:8080"), ("http://[::1]:11434", "http://[::1]:11434"),
                              ("127.0.0.2", "http://127.0.0.2:11434")]:
            self.assertEqual(ollama_local.loopback_host(raw), expected)

    def test_rejected_hosts(self):
        for raw in ("http://0.0.0.0:11434", "http://192.168.1.10:11434", "https://127.0.0.1:11434",
                    "http://ollama.com", "http://user:pw@127.0.0.1:11434", "http://127.0.0.1:11434/api",
                    "http://127.0.0.1.nip.io:11434", "http://[::ffff:8.8.8.8]:11434", "http://127.0.0.1:99999"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                ollama_local.loopback_host(raw)

    def test_model_names(self):
        self.assertEqual(ollama_local.local_model_name(None), "qwen3-vl:2b")
        self.assertEqual(ollama_local.local_model_name("qwen2.5vl:3b"), "qwen2.5vl:3b")
        for bad in ("gpt-oss:120b-cloud", "qwen3-vl:235b-cloud", "registry.example.com/x:1", "../x", "a b", "Qwen3-VL"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ollama_local.local_model_name(bad)

    def test_settings_from_environment(self):
        env = {"VIRASAT_OLLAMA_MODEL": "qwen3-vl:4b", "VIRASAT_OLLAMA_MAX_FRAMES": "4", "VIRASAT_OLLAMA_THINK": "0"}
        with patch.dict(os.environ, env):
            cfg = ollama_local.settings()
        self.assertEqual((cfg["model_id"], cfg["max_frames"], cfg["think"]), ("qwen3-vl:4b", 4, False))
        with patch.dict(os.environ, {"VIRASAT_OLLAMA_THINK": "omit"}):
            self.assertIsNone(ollama_local.settings()["think"])
        clean_env = {k: v for k, v in os.environ.items() if not k.startswith("VIRASAT_")}
        with patch.dict(os.environ, clean_env, clear=True):
            cfg = ollama_local.settings()
        self.assertEqual((cfg["host"], cfg["model_id"], cfg["mode"], cfg["think"], cfg["max_frames"]),
                         ("http://127.0.0.1:11434", "qwen3-vl:2b", "native", False, 6))
        with patch.dict(os.environ, {"VIRASAT_OLLAMA_THINK": "yes"}), self.assertRaises(ValueError):
            ollama_local.settings()


@unittest.skipUnless(HAVE_STRANDS, "strands-agents not installed")
class BedrockGateTests(unittest.TestCase):
    def test_gate_blocks_model_creation(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("VIRASAT_ALLOW_CLOUD", None)
            for call in (bedrock.provider, lambda: bedrock.model_factory("assess")):
                with self.assertRaises(RuntimeError):
                    call()

    def test_settings_defaults(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(bedrock.settings(), {"model_id": "us.amazon.nova-2-lite-v1:0", "region": "us-east-1"})


if __name__ == "__main__":
    unittest.main()
