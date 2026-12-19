"""Sprint 11: opt-in Strands engine for Full recipe and Cooking Rescue.

Offline only. The real Strands SDK classes run; the Ollama transport
(ollama.AsyncClient) and the model metadata request (httpx.Client) are
replaced by in-process fakes, and every socket connection is refused and
recorded. Tests that need the SDK skip with a reason when it is absent.
"""
import io
import json
import logging
import os
import sys
import tempfile
import time
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import core
from agents import engine, local_pipeline, ollama_local, s11_strands
from agents.s11_strands_check import MockOllama, MockShow, collecting, main as check_main, mocked_boundary
from agents.tests.helpers import (COMPOSE, DRY, HALWA_STEP, HAVE_PIL, STEAM, FakeProvider, jpeg, observations,
                                  photo, write_frames)

try:
    import ollama  # noqa: F401
    import strands  # noqa: F401
    from strands.models.ollama import OllamaModel
except ImportError:  # pragma: no cover
    HAVE_STRANDS = False
else:
    HAVE_STRANDS = True

NEEDS_SDK = unittest.skipUnless(HAVE_STRANDS, "strands-agents with the Ollama extra is not installed")
CLEAN = {k: v for k, v in os.environ.items() if not k.startswith("VIRASAT_")}
LOCAL = {**CLEAN, "VIRASAT_ALLOW_CLOUD": "0", "AWS_EC2_METADATA_DISABLED": "true", "HF_HUB_OFFLINE": "1",
         "OLLAMA_NO_CLOUD": "1"}
STRANDS = {**LOCAL, "VIRASAT_LOCAL_ENGINE": "strands"}


def titles():
    return [r["format"]["title"] if "format" in r else ("tools" if r.get("tools") else "stream")
            for r in MockOllama.requests]


class EngineChoiceTests(unittest.TestCase):
    def test_unset_empty_and_auto_keep_the_default(self):
        for value in (None, "", "  ", "auto", "AUTO"):
            env = dict(CLEAN) if value is None else {**CLEAN, s11_strands.ENV: value}
            with self.subTest(value=value), patch.dict(os.environ, env, clear=True):
                self.assertEqual(s11_strands.engine_choice(), "auto")

    def test_explicit_strands(self):
        for value in ("strands", " Strands "):
            with self.subTest(value=value), patch.dict(os.environ, {**CLEAN, s11_strands.ENV: value}, clear=True):
                self.assertEqual(s11_strands.engine_choice(), "strands")

    def test_invalid_and_paid_values_are_rejected(self):
        for value in ("bedrock", "cloud", "nova", "openai", "anthropic", "compact", "strand", "1", "strands,bedrock"):
            with self.subTest(value=value), patch.dict(os.environ, {**CLEAN, s11_strands.ENV: value}, clear=True):
                with self.assertRaises(ValueError) as ctx:
                    s11_strands.engine_choice()
                self.assertIn("VIRASAT_LOCAL_ENGINE", str(ctx.exception))
                with self.assertRaises(RuntimeError) as ctx:  # surfaced by the pipeline before any model work
                    local_pipeline.assess(HALWA_STEP, photo(), provider=FakeProvider())
                self.assertIn("configuration error", str(ctx.exception))


class DefaultRoutingTests(unittest.TestCase):
    """Unset or auto must take exactly the pre-Sprint 11 route."""

    def _route(self, env, rescue):
        sentinel = FakeProvider()
        with patch.dict(os.environ, env, clear=True), \
                patch("agents.local_compact.open_model", return_value=None) as compact, \
                patch.object(ollama_local, "provider", return_value=sentinel) as default, \
                patch.object(s11_strands, "open_provider") as strands_engine, ExitStack() as stack:
            call, frames = local_pipeline._setup(None, rescue=rescue, stack=stack)
            call("rescue" if rescue else "compose", "s", [{"text": "x"}])
        compact.assert_called_once()
        default.assert_called_once()
        strands_engine.assert_not_called()
        self.assertEqual(frames, 6)
        self.assertEqual(sentinel.roles(), ["rescue" if rescue else "compose"])
        return default.call_args.kwargs["deadline"]

    def test_unset_and_auto(self):
        for env in (CLEAN, {**CLEAN, "VIRASAT_LOCAL_ENGINE": "auto"}):
            with self.subTest(env=env.get("VIRASAT_LOCAL_ENGINE")):
                self.assertEqual(self._route(env, rescue=False), 120)
                self.assertEqual(self._route(env, rescue=True), 120)

    def test_compact_runner_still_preferred_by_default(self):
        compact = FakeProvider()
        compact.deadline = None
        with patch.dict(os.environ, CLEAN, clear=True), \
                patch("agents.local_compact.open_model", return_value=compact), \
                patch.object(ollama_local, "provider") as default, ExitStack() as stack, \
                collecting() as trace:
            call, _ = local_pipeline._setup(None, stack=stack)
            call("compose", "s", [{"text": "x"}])
        default.assert_not_called()
        self.assertEqual(compact.roles(), ["compose"])
        self.assertAlmostEqual(compact.deadline, 210, delta=1)  # unchanged detailed allowance for the compact runner
        self.assertEqual([(r["engine"], r["path"], r["status"]) for r in trace.records],
                         [("auto", "compact", "ok")])

    def test_injected_provider_wins_for_both_engines(self):
        for env in (CLEAN, {**CLEAN, "VIRASAT_LOCAL_ENGINE": "strands"}):
            fake = FakeProvider(rescue=DRY)
            with self.subTest(engine=env.get("VIRASAT_LOCAL_ENGINE")), patch.dict(os.environ, env, clear=True), \
                    patch.object(s11_strands, "open_provider") as strands_engine:
                self.assertEqual(local_pipeline.assess(HALWA_STEP, photo(), provider=fake)["decision"], "proceed")
                with tempfile.TemporaryDirectory() as folder:
                    obs = observations()
                    write_frames(Path(folder), obs)
                    local_pipeline.build_recipe(obs, Path(folder), provider=FakeProvider())
            strands_engine.assert_not_called()
            self.assertEqual(fake.roles(), ["rescue"])


class _Boundary(unittest.TestCase):
    """Real Strands SDK, fake transport, refused sockets."""

    env = STRANDS

    def setUp(self):
        MockOllama.reset()
        MockShow.metadata = {"capabilities": ["completion", "vision"]}
        self.attempts = []
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, self.env, clear=True))
        stack.enter_context(mocked_boundary(self.attempts))
        self.trace = stack.enter_context(collecting())
        # Shortcuts that the strands engine must never reach.
        self.compact = stack.enter_context(patch("agents.local_compact.open_model",
                                                 side_effect=AssertionError("compact runner used")))
        self.default = stack.enter_context(patch.object(ollama_local, "provider",
                                                        side_effect=AssertionError("default provider used")))
        stack.enter_context(patch.object(ollama_local.MotionModel, "__init__",
                                         side_effect=AssertionError("MotionModel used")))
        stack.enter_context(patch("agents.brief.generate", side_effect=AssertionError("brief shortcut used")))

    def tearDown(self):
        self.assertEqual(self.attempts, [], "a real network connection was attempted")

    def recipe(self, obs=None):
        with tempfile.TemporaryDirectory() as folder:
            obs = obs or observations()
            write_frames(Path(folder), obs)
            return local_pipeline.build_recipe(obs, Path(folder)), obs

    def paths(self):
        return [(r["role"], r["path"], r["status"]) for r in self.trace.records if r["engine"] == "strands"]


@NEEDS_SDK
class ExplicitRoutingTests(_Boundary):
    env = {**STRANDS, "VIRASAT_BRIEF": "1"}  # brief is a default-path shortcut; strands ignores it

    def test_full_recipe_uses_one_native_model_in_order(self):
        created = []
        real_init = OllamaModel.__init__

        def count(model, *args, **kwargs):
            created.append(kwargs)
            real_init(model, *args, **kwargs)

        with patch.object(OllamaModel, "__init__", count):
            recipe, obs = self.recipe()
        core.validate(recipe, obs)
        self.assertEqual(len(created), 1)  # one model per request
        self.assertEqual(titles(), ["ObserveOutput", "ComposeOutput", "VerifyOutput"])
        self.assertEqual(self.paths(), [("observe", "strands-native", "ok"), ("compose", "strands-native", "ok"),
                                        ("verify", "strands-native", "ok")])
        limits = [r["options"]["num_predict"] for r in MockOllama.requests]
        self.assertEqual(limits, [ollama_local.MAX_TOKENS[r] for r in ("observe", "compose", "verify")])
        for request in MockOllama.requests:
            self.assertEqual(request["model"], "qwen3-vl:2b")
            self.assertFalse(request["stream"])
            self.assertIs(request["think"], False)
            self.assertEqual(request["options"]["num_ctx"], 16384)
        images = [img for m in MockOllama.requests[0]["messages"] for img in m.get("images", [])]
        self.assertEqual(len(images), 1)
        self.assertEqual({c.host for c in MockOllama.instances}, {"http://127.0.0.1:11434"})
        self.assertEqual([url for url, _, _ in MockShow.calls], ["http://127.0.0.1:11434/api/show"])  # once

    def test_rescue_uses_the_sdk_stream(self):
        result = local_pipeline.assess(HALWA_STEP, photo())
        self.assertEqual(result["decision"], "continue")
        self.assertEqual(titles(), ["stream"])
        request = MockOllama.requests[0]
        self.assertTrue(request["stream"])
        self.assertEqual(request["tools"], [])
        self.assertEqual(request["options"]["num_predict"], ollama_local.MAX_TOKENS["rescue"])
        self.assertEqual(request["options"]["num_ctx"], ollama_local.RESCUE_CTX)
        self.assertEqual(self.paths(), [("rescue", "strands-stream", "ok")])

    def test_rescue_rules_still_abstain_on_unclear_answers(self):
        MockOllama.replies["_text"] = STEAM["text"]
        self.assertEqual(local_pipeline.assess(HALWA_STEP, photo())["decision"], "uncertain")

    def test_proxy_environment_is_ignored(self):
        with patch.dict(os.environ, {"HTTP_PROXY": "http://10.0.0.1:3128", "HTTPS_PROXY": "http://10.0.0.1:3128",
                                     "ALL_PROXY": "socks5://10.0.0.1:1080"}):
            local_pipeline.assess(HALWA_STEP, photo())
        self.assertEqual(MockOllama.instances[0].kwargs, {"trust_env": False, "follow_redirects": False,
                                                          "timeout": 300})
        self.assertFalse(MockShow.calls[0][2]["trust_env"])

    def test_no_bedrock_model_is_built(self):
        from strands.models import bedrock
        with patch.object(bedrock.BedrockModel, "__init__", side_effect=AssertionError("Bedrock used")):
            self.recipe()
            local_pipeline.assess(HALWA_STEP, photo())
        self.assertEqual(len(self.paths()), 4)

    def test_logs_contain_only_role_path_status_and_time(self):
        with self.assertLogs("agents.s11_strands", level="INFO") as logs:
            self.recipe()
        text = "\n".join(logs.output)
        self.assertIn("engine=strands role=compose path=strands-native status=ok elapsed=", text)
        for secret in ("cheeni", "Gajar", "halwa", "spatula", "/9j/"):
            self.assertNotIn(secret.lower(), text.lower())


@NEEDS_SDK
class CompactAgentTests(unittest.TestCase):
    def test_real_agent_forwards_image_and_prompt_once(self):
        from agents.strands_compact import AgentCompact
        model = AgentCompact(None, ollama_local.settings())
        seen = []

        def complete(prompt, image):
            seen.append((prompt, image))
            return {"action": "stirring"}

        with mocked_boundary([]):
            result = model._turn("observe", "describe", b"jpeg", complete)
        self.assertEqual(json.loads(result), {"action": "stirring"})
        self.assertEqual(seen, [("describe", b"jpeg")])

    def test_missing_runner_stops_without_standard_model(self):
        with patch.dict(os.environ, {"VIRASAT_LOCAL_ENGINE": "strands-compact"}), \
                patch("agents.local_compact.open_model", return_value=None), \
                patch("agents.ollama_local.provider") as other, ExitStack() as stack:
            with self.assertRaisesRegex(RuntimeError, "verified local"):
                local_pipeline._setup(None, stack=stack)
            other.assert_not_called()


@NEEDS_SDK
class AgentModeTests(_Boundary):
    env = {**STRANDS, "VIRASAT_OLLAMA_MODE": "agent"}

    def test_full_recipe_through_a_real_strands_agent(self):
        from strands import Agent
        built = []
        real_init = Agent.__init__

        def spy(agent, *args, **kwargs):
            built.append(kwargs)
            real_init(agent, *args, **kwargs)

        with patch.object(Agent, "__init__", spy):
            recipe, obs = self.recipe()
        core.validate(recipe, obs)
        self.assertEqual(len(built), 3)
        for kwargs in built:
            self.assertIsInstance(kwargs["model"], OllamaModel)  # never the SDK default model
            self.assertEqual(kwargs["tools"], [])
            self.assertEqual(kwargs["retry_strategy"]._max_attempts, 1)
        self.assertEqual(titles(), ["tools", "tools", "tools"])
        self.assertEqual([p for _, p, _ in self.paths()], ["strands-agent"] * 3)

    def test_rescue_stays_on_the_stream(self):
        local_pipeline.assess(HALWA_STEP, photo())
        self.assertEqual(self.paths(), [("rescue", "strands-stream", "ok")])


@NEEDS_SDK
class FailureTests(_Boundary):
    def test_malformed_output_is_not_retried_or_replaced(self):
        MockOllama.raw["ObserveOutput"] = "{not json"
        with self.assertRaises(ValueError):
            self.recipe()
        self.assertEqual(titles(), ["ObserveOutput"])
        self.assertEqual(self.paths(), [("observe", "strands-native", "invalid")])

    def test_malformed_rescue_answer_abstains(self):
        MockOllama.replies["_text"] = "{\"decision\": \"proceed\"}"
        self.assertEqual(local_pipeline.assess(HALWA_STEP, photo())["decision"], "uncertain")
        self.assertEqual(self.paths(), [("rescue", "strands-stream", "invalid")])

    def test_false_evidence_is_dropped(self):
        invented = json.loads(json.dumps(COMPOSE))
        for step in invented["steps"]:
            step["speech"] = [{"segment_id": "S9", "quote": "Add two cups of ghee."}]
            step["visual"] = ["F7"]
        MockOllama.replies["ComposeOutput"] = invented
        with self.assertRaises(ValueError) as ctx:
            self.recipe()
        self.assertIn("grounded", str(ctx.exception))
        self.assertEqual(titles(), ["ObserveOutput", "ComposeOutput"])  # no review of ungrounded steps

    def test_rejected_steps_are_removed(self):
        MockOllama.replies["VerifyOutput"] = {"steps": [
            {"step": i, "verdict": "unsupported", "unsupported_claims": "x", "conflict": "", "question": ""}
            for i in (1, 2, 3)]}
        with self.assertRaises(ValueError) as ctx:
            self.recipe()
        self.assertIn("rejected", str(ctx.exception))

    def test_one_shared_deadline_stops_a_slow_model(self):
        MockOllama.delay = 5
        real = ollama_local.settings

        def short(*, detailed=False):
            return dict(real(detailed=detailed), deadline=0.3, rescue_deadline=0.3)

        started = time.monotonic()
        with patch.object(ollama_local, "settings", short):
            with self.assertRaises(RuntimeError):
                self.recipe()
            with self.assertRaises(RuntimeError):
                local_pipeline.assess(HALWA_STEP, photo())
        self.assertLess(time.monotonic() - started, 4)
        self.assertEqual([s for _, _, s in self.paths()], ["timeout", "timeout"])

    def test_missing_model_is_not_downloaded(self):
        class Missing(MockShow):
            def post(self, url, json=None):
                MockShow.calls.append((url, json, self.kwargs))
                from types import SimpleNamespace
                return SimpleNamespace(status_code=404)

        with patch("httpx.Client", Missing), self.assertRaises(RuntimeError) as ctx:
            local_pipeline.assess(HALWA_STEP, photo())
        self.assertIn("not installed", str(ctx.exception))
        self.assertEqual(MockOllama.requests, [])
        self.assertTrue(all(url.endswith("/api/show") for url, _, _ in MockShow.calls))


@NEEDS_SDK
class LocalOnlyTests(_Boundary):
    def test_remote_hosts_and_cloud_models_are_refused(self):
        for key, value in (("VIRASAT_OLLAMA_HOST", "http://192.168.1.10:11434"),
                           ("VIRASAT_OLLAMA_HOST", "https://ollama.com"),
                           ("VIRASAT_OLLAMA_HOST", "http://0.0.0.0:11434"),
                           ("VIRASAT_OLLAMA_MODEL", "qwen3-vl:235b-cloud"),
                           ("VIRASAT_OLLAMA_MODEL", "registry.example.com/qwen:2b")):
            with self.subTest(**{key: value}), patch.dict(os.environ, {key: value}):
                with self.assertRaises(RuntimeError) as ctx:
                    local_pipeline.assess(HALWA_STEP, photo())
                self.assertIn("configuration error", str(ctx.exception))
        self.assertEqual((MockShow.calls, MockOllama.requests), ([], []))

    def test_remotely_served_or_text_only_models_are_refused(self):
        for metadata in ({"capabilities": ["completion", "vision"], "remote_host": "https://ollama.com:443"},
                         {"capabilities": ["completion", "vision"], "remote_model": "qwen3-vl:235b"},
                         {"capabilities": ["completion"]}):
            MockShow.metadata = metadata
            with self.subTest(metadata=metadata), self.assertRaises(RuntimeError):
                local_pipeline.assess(HALWA_STEP, photo())
        self.assertEqual(MockOllama.requests, [])

    def test_engine_cannot_select_a_paid_provider(self):
        with patch.dict(os.environ, {"VIRASAT_LOCAL_ENGINE": "bedrock", "VIRASAT_ALLOW_CLOUD": "1"}), \
                patch("agents.bedrock.provider", side_effect=AssertionError("Bedrock used")):
            with self.assertRaises(RuntimeError):
                self.recipe()
        self.assertEqual((MockShow.calls, MockOllama.requests), ([], []))

    def test_role_outside_full_and_rescue_is_refused(self):
        factory = s11_strands.OllamaFactory(ollama_local.settings(), rescue=False)
        with self.assertRaises(ValueError):
            factory("assess")
        with self.assertRaises(ValueError):
            s11_strands.OllamaFactory(ollama_local.settings(), rescue=True)("compose")


class DependencyAbsenceTests(unittest.TestCase):
    def test_missing_sdk_fails_without_fallback(self):
        with patch.dict(os.environ, STRANDS, clear=True), \
                patch.dict(sys.modules, {"strands.models.ollama": None}), \
                patch("agents.local_compact.open_model") as compact, \
                patch.object(ollama_local, "provider") as default:
            with self.assertRaises(RuntimeError) as ctx:
                local_pipeline.build_recipe(observations(), Path("."))
            self.assertIn("strands-agents", str(ctx.exception))
            with self.assertRaises(RuntimeError):
                local_pipeline.assess(HALWA_STEP, photo())
        compact.assert_not_called()
        default.assert_not_called()


class PhotoAbstentionTests(unittest.TestCase):
    """Photos judged without a model never build the strands model."""

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, STRANDS, clear=True))
        self.open = stack.enter_context(patch.object(s11_strands, "open_provider",
                                                     side_effect=AssertionError("model built")))

    def test_too_small_photo(self):
        result = local_pipeline.assess(HALWA_STEP, jpeg(100, 80))
        self.assertEqual(result["decision"], "uncertain")
        self.open.assert_not_called()

    @unittest.skipUnless(HAVE_PIL, "Pillow is not installed")
    def test_dark_bright_and_flat_photos(self):
        for kind in ("dark", "bright", "flat"):
            with self.subTest(kind=kind):
                self.assertEqual(local_pipeline.assess(HALWA_STEP, photo(kind))["decision"], "uncertain")
        self.open.assert_not_called()

    def test_invalid_photo_is_rejected_before_inference(self):
        with self.assertRaises(ValueError):
            local_pipeline.assess(HALWA_STEP, b"not a jpeg")
        self.open.assert_not_called()


@NEEDS_SDK
class HarnessTests(unittest.TestCase):
    def test_offline_harness_reports_observed_paths(self):
        out = io.StringIO()
        with patch.dict(os.environ, LOCAL, clear=True), redirect_stdout(out):
            code = check_main(["--offline"])
        text = out.getvalue()
        self.assertEqual(code, 0, text)
        self.assertIn("Not a live integration", text)
        for role, path in (("observe", "strands-native"), ("compose", "strands-native"),
                           ("verify", "strands-native"), ("rescue", "strands-stream")):
            self.assertRegex(text, rf"MOCK engine=strands role={role}\s+path={path}\s+status=ok")
        self.assertIn("socket attempts=0", text)
        self.assertNotIn("LIVE", text)

    def test_live_smoke_skips_when_runtime_is_absent(self):
        out = io.StringIO()
        env = {**LOCAL, "VIRASAT_OLLAMA_HOST": "http://127.0.0.1:9"}
        attempts = []
        from agents.s11_strands_check import no_network
        with patch.dict(os.environ, env, clear=True), no_network(attempts), redirect_stdout(out):
            code = check_main([])
        self.assertEqual(code, 2, out.getvalue())
        self.assertIn("SKIP live smoke", out.getvalue())
        self.assertNotIn("served by the Strands engine.", out.getvalue())
        self.assertEqual(attempts, [("127.0.0.1", 9)])  # only the loopback metadata probe

    def test_network_guard_refuses_connections(self):
        import socket
        attempts = []
        from agents.s11_strands_check import no_network
        with no_network(attempts), self.assertRaises(ConnectionRefusedError):
            socket.create_connection(("93.184.216.34", 80), timeout=1)
        self.assertEqual(attempts, [("93.184.216.34", 80)])


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    unittest.main()
