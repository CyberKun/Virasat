"""Sprint 12: prefer-strands policy, compact Agent reliability and grounding.

Offline. The real Strands Agent, CompactLocal, AgentCompact, engine and
rescue code run. The compact Windows runner is replaced by the in-process
fake in agents.s12_fakes, and every socket connection is refused and
recorded. Tests that need the SDK skip with a reason when it is absent. The
one live test runs only with VIRASAT_S12_LIVE=1.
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

from agents import local_pipeline, ollama_local, s11_strands, s12_engine, s12_grounding
from agents.s11_strands_check import no_network
from agents.s12_compare import collecting, main as compare_main, pasta_observations, run_offline_engine
from agents.s12_fakes import WET_PAN, FakeOpen, default_answer, http_error
from agents.tests.helpers import HALWA_STEP, FakeProvider, jpeg, photo, write_frames

try:
    import strands  # noqa: F401
    from strands import Agent  # noqa: F401
except ImportError:  # pragma: no cover
    HAVE_SDK = False
else:
    HAVE_SDK = True

NEEDS_SDK = unittest.skipUnless(HAVE_SDK, "strands-agents is not installed")
CLEAN = {k: v for k, v in os.environ.items() if not k.startswith("VIRASAT_")}
LOCAL = {**CLEAN, "VIRASAT_ALLOW_CLOUD": "0", "AWS_EC2_METADATA_DISABLED": "true", "HF_HUB_OFFLINE": "1",
         "OLLAMA_NO_CLOUD": "1", "OTEL_SDK_DISABLED": "true"}
PREFER = {**LOCAL, "VIRASAT_LOCAL_ENGINE": "prefer-strands"}
STRICT = {**LOCAL, "VIRASAT_LOCAL_ENGINE": "strands-compact"}
NO_SDK = {"strands": None, "strands.models.model": None, "agents.strands_compact": None}
PASTA = pasta_observations()
PASTA_TEXT = {s["start"]: s["text"] for s in PASTA["segments"]}


def answer_with(**overrides):
    """default_answer with per-schema overrides: a value, a callable(request) or an exception."""
    def answer(name, request):
        if name in overrides:
            value = overrides[name]
            if isinstance(value, BaseException):
                return value
            return value(request) if callable(value) else value
        return default_answer(name, request)
    return answer


def fields(request):
    return request["response_format"]["json_schema"]["schema"]["properties"]


def prompt_text(request):
    return next(c["text"] for c in request["messages"][0]["content"] if c["type"] == "text")


class _Offline(unittest.TestCase):
    env = PREFER

    def setUp(self):
        self.attempts = []
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, self.env, clear=True))
        stack.enter_context(no_network(self.attempts))
        self.trace = stack.enter_context(collecting())
        self.default = stack.enter_context(patch.object(ollama_local, "provider",
                                                        side_effect=AssertionError("default provider used")))
        self.open = FakeOpen()
        self.opener = stack.enter_context(patch("agents.local_compact.open_model", self.open))

    def tearDown(self):
        self.assertEqual(self.attempts, [], "a network connection was attempted")

    def use(self, answer=None, **kw):
        self.open.answer = answer or answer_with(**kw)

    def recipe(self, obs=None):
        obs = obs or PASTA
        with tempfile.TemporaryDirectory() as folder:
            write_frames(Path(folder), obs)
            return local_pipeline.build_recipe(obs, Path(folder))

    def roles(self):
        return [(r["role"], r["path"], r["status"], r.get("sdk_turns")) for r in self.trace.roles]

    def requests(self):
        return self.open.requests()

    def closed(self):
        return [r.closed for r in self.open.runners]


# --------------------------------------------------------------------------
# Selection
# --------------------------------------------------------------------------

class ChoiceTests(unittest.TestCase):
    def test_prefer_strands_is_accepted(self):
        for value in ("prefer-strands", " Prefer-Strands "):
            with self.subTest(value=value), patch.dict(os.environ, {**CLEAN, s11_strands.ENV: value}, clear=True):
                self.assertEqual(s11_strands.engine_choice(), "prefer-strands")

    def test_near_misses_and_paid_values_are_still_rejected(self):
        for value in ("prefer", "prefer-bedrock", "prefer_strands", "strands-prefer", "bedrock"):
            with self.subTest(value=value), patch.dict(os.environ, {**CLEAN, s11_strands.ENV: value}, clear=True):
                with self.assertRaisesRegex(ValueError, "prefer-strands"):
                    s11_strands.engine_choice()

    def test_unset_and_auto_never_consult_the_new_policy(self):
        for env in (CLEAN, {**CLEAN, s11_strands.ENV: "auto"}):
            sentinel = FakeProvider()
            with self.subTest(engine=env.get(s11_strands.ENV)), patch.dict(os.environ, env, clear=True), \
                    patch("agents.local_compact.open_model", return_value=None) as compact, \
                    patch.object(ollama_local, "provider", return_value=sentinel), \
                    patch.object(s12_engine, "sdk_missing", side_effect=AssertionError("policy used")), \
                    patch.object(s12_engine, "open_agent", side_effect=AssertionError("policy used")), \
                    ExitStack() as stack:
                call, frames = local_pipeline._setup(None, stack=stack)
                call("compose", "s", [{"text": "x"}])
            compact.assert_called_once()
            self.assertEqual(compact.call_args.kwargs, {})  # the auto startup limit is unchanged
            self.assertEqual(frames, 6)

    def test_injected_provider_wins(self):
        for env in (PREFER, STRICT):
            fake = FakeProvider()
            with self.subTest(engine=env[s11_strands.ENV]), patch.dict(os.environ, env, clear=True), \
                    patch.object(s12_engine, "open_agent", side_effect=AssertionError("policy used")):
                local_pipeline.assess(HALWA_STEP, photo(), provider=fake)
            self.assertEqual(fake.roles(), ["rescue"])

    def test_explicit_strands_keeps_its_own_route(self):
        with patch.dict(os.environ, {**LOCAL, s11_strands.ENV: "strands"}, clear=True), \
                patch.object(s11_strands, "open_provider", return_value=FakeProvider()) as direct, \
                patch.object(s12_engine, "open_agent", side_effect=AssertionError("compact agent used")), \
                ExitStack() as stack:
            local_pipeline._setup(None, stack=stack)
        direct.assert_called_once()


@NEEDS_SDK
class PreferTests(_Offline):
    def test_agent_route_serves_full_recipe_and_photo(self):
        recipe = self.recipe()
        result = local_pipeline.assess(HALWA_STEP, photo())
        self.assertEqual(result["decision"], "continue")
        self.assertTrue(recipe["steps"])
        self.assertEqual(self.roles(), [("observe", "strands-compact-agent", "ok", 1),
                                        ("compose", "strands-compact-agent", "ok", 1),
                                        ("verify", "strands-compact-agent", "ok", 1),
                                        ("rescue", "strands-compact-agent", "ok", 1)])
        self.assertEqual({r["engine"] for r in self.trace.roles}, {"prefer-strands"})
        self.assertEqual([(s["scope"], s["actual"], s["fallback"]) for s in self.trace.selection],
                         [("full", "strands-compact-agent", ""), ("rescue", "strands-compact-agent", "")])
        self.assertEqual(self.requests(), ["motion", "compose", "verify", "rescue"])  # one call per role
        self.assertEqual([c["startup_limit"] for c in self.open.calls], [60, 60])  # bounded, one start each
        self.assertEqual(self.closed(), [1, 1])
        self.default.assert_not_called()

    def test_agents_are_tool_free_with_an_explicit_local_model_and_no_retries(self):
        from strands import Agent
        from strands.models import bedrock
        from agents.strands_compact import LocalCompletion
        built = []
        real = Agent.__init__

        def spy(agent, *args, **kwargs):
            built.append(kwargs)
            real(agent, *args, **kwargs)

        with patch.object(Agent, "__init__", spy), \
                patch.object(bedrock.BedrockModel, "__init__", side_effect=AssertionError("Bedrock used")):
            self.recipe()
            local_pipeline.assess(HALWA_STEP, photo())
        self.assertEqual(len(built), 4)
        for kwargs in built:
            self.assertIsInstance(kwargs["model"], LocalCompletion)
            self.assertEqual(kwargs["model"].model_id, "qwen3-vl:2b")
            self.assertEqual(kwargs["tools"], [])
            self.assertEqual(kwargs["retry_strategy"]._max_attempts, 1)

    def test_single_frame_and_zero_frame_settings(self):
        many = pasta_observations(frames=(66.0, 68.5, 72.0))
        with ExitStack() as stack:
            _, frames = local_pipeline._setup(None, stack=stack)
        self.assertEqual(frames, 1)
        self.recipe(many)
        images = [c for r in self.open.runners[-1].requests for c in r["messages"][0]["content"]
                  if c["type"] == "image_url"]
        self.assertEqual(len(images), 1)
        with patch.dict(os.environ, {"VIRASAT_OLLAMA_MAX_FRAMES": "0"}):
            with ExitStack() as stack:
                _, frames = local_pipeline._setup(None, stack=stack)
            self.assertEqual(frames, 0)
            self.trace.roles.clear()
            self.recipe(many)
        # Only executed roles are counted: no frame means no observe call.
        self.assertEqual([r[0] for r in self.roles()], ["compose", "verify"])
        self.assertEqual(self.open.runners[-1].names(), ["compose", "verify"])

    def test_full_recipe_uses_the_detailed_deadline_and_rescue_its_own(self):
        self.recipe()
        local_pipeline.assess(HALWA_STEP, photo())
        full, rescue = self.open.runners
        # Motion requests use the client timeout, which observe sets from the same shared deadline.
        self.assertAlmostEqual(full.timeout, 210, delta=2)
        self.assertAlmostEqual(full.timeouts[1], 210, delta=2)  # compose
        self.assertAlmostEqual(rescue.timeouts[0], 120, delta=2)


class FallbackTests(unittest.TestCase):
    def setUp(self):
        self.attempts = []
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(no_network(self.attempts))
        self.trace = stack.enter_context(collecting())
        self.addCleanup(lambda: self.assertEqual(self.attempts, []))

    def test_missing_sdk_keeps_the_prior_route_with_a_reason(self):
        compact = FakeProvider()
        with patch.dict(os.environ, PREFER, clear=True), patch.dict(sys.modules, NO_SDK), \
                patch("agents.local_compact.open_model", return_value=compact) as opened, \
                patch.object(ollama_local, "provider") as default, ExitStack() as stack, \
                self.assertLogs("agents.s12_engine", level="WARNING") as logs:
            call, frames = local_pipeline._setup(None, stack=stack)
            call("compose", "s", [{"text": "x"}])
        opened.assert_called_once()
        self.assertEqual(opened.call_args.kwargs, {})  # the auto runner start, unchanged
        default.assert_not_called()
        self.assertEqual(frames, 6)
        record = logs.records[-1].s12  # assertLogs replaces the collector on this logger
        self.assertEqual((record["fallback"], record["actual"]), ("sdk-missing", "compact"))
        self.assertEqual([(r["engine"], r["path"]) for r in self.trace.roles], [("prefer-strands", "compact")])
        self.assertIn("reason=sdk-missing", "\n".join(logs.output))

    def test_unavailable_runner_uses_the_shared_provider_without_a_second_start(self):
        sentinel = FakeProvider()
        with patch.dict(os.environ, PREFER, clear=True), \
                patch("agents.local_compact.open_model", return_value=None) as opened, \
                patch.object(ollama_local, "provider", return_value=sentinel) as default, ExitStack() as stack:
            call, frames = local_pipeline._setup(None, rescue=True, stack=stack)
            call("rescue", "s", [{"text": "x"}])
        opened.assert_called_once()
        self.assertEqual(opened.call_args.kwargs, {"startup_limit": 60})
        self.assertEqual(default.call_args.kwargs["deadline"], 120)
        self.assertEqual(frames, 6)
        record = self.trace.selection[-1]
        self.assertEqual((record["actual"], record["scope"]), ("default-strands-provider", "rescue"))
        self.assertIn(record["fallback"], ("verified-runner-unavailable", "unsupported-platform"))

    def test_preflight_failure_is_not_hidden_by_a_fallback(self):
        with patch.dict(os.environ, PREFER, clear=True), \
                patch("agents.local_compact.open_model", side_effect=RuntimeError("Local Ollama server is not reachable")), \
                patch.object(ollama_local, "provider") as default, ExitStack() as stack:
            with self.assertRaisesRegex(RuntimeError, "not reachable"):
                local_pipeline._setup(None, stack=stack)
        default.assert_not_called()

    def test_strict_route_fails_closed(self):
        with patch.dict(os.environ, STRICT, clear=True), patch.dict(sys.modules, NO_SDK), \
                patch("agents.local_compact.open_model") as opened, patch.object(ollama_local, "provider") as default:
            with self.assertRaisesRegex(RuntimeError, "strands-agents"):
                local_pipeline.build_recipe(PASTA, Path("."))
        opened.assert_not_called()
        with patch.dict(os.environ, STRICT, clear=True), \
                patch("agents.local_compact.open_model", return_value=None), ExitStack() as stack:
            with self.assertRaisesRegex(RuntimeError, "verified local"):
                local_pipeline._setup(None, stack=stack)
        default.assert_not_called()


# --------------------------------------------------------------------------
# Failures after a model call has started
# --------------------------------------------------------------------------

@NEEDS_SDK
class AfterStartTests(_Offline):
    def test_runner_error_mid_request_is_not_retried_or_replaced(self):
        self.use(compose=http_error(503))
        with self.assertRaises(RuntimeError):
            self.recipe()
        self.assertEqual(self.requests(), ["motion", "compose"])
        self.assertEqual(self.roles()[-1], ("compose", "strands-compact-agent", "unavailable", 0))
        self.assertEqual(self.closed(), [1])
        self.assertEqual(len(self.trace.selection), 1)
        self.default.assert_not_called()

    def test_truncated_review_is_invalid_and_not_retried(self):
        self.use(verify=lambda request: (json.dumps({k: "yes" for k in fields(request)}), "length"))
        with self.assertRaises(ValueError):
            self.recipe()
        self.assertEqual(self.requests(), ["motion", "compose", "verify"])
        self.assertEqual(self.roles()[-1][2], "invalid")

    def test_sdk_failures_map_to_safe_errors(self):
        from strands.types.exceptions import (ContextWindowOverflowException, EventLoopException,
                                              MaxTokensReachedException)
        cases = ((EventLoopException(Exception("x")), RuntimeError), (ContextWindowOverflowException("x"), RuntimeError),
                 (MaxTokensReachedException("x"), ValueError), (TimeoutError("x"), RuntimeError),
                 (KeyError("x"), ValueError), (OSError("x"), RuntimeError))
        for raised, expected in cases:
            with self.subTest(raised=type(raised).__name__), \
                    patch("agents.strands_compact.Agent.__call__", side_effect=raised):
                with self.assertRaises(expected) as ctx:
                    self.recipe()
                self.assertNotIsInstance(ctx.exception, (KeyError, OSError))
        self.default.assert_not_called()
        self.assertTrue(all(c == 1 for c in self.closed()))

    def test_incomplete_agent_turn_is_invalid(self):
        from agents import strands_compact

        class Stops(strands_compact.LocalCompletion):
            async def stream(self, *args, **kwargs):
                async for event in super().stream(*args, **kwargs):
                    if "messageStop" in event:
                        event = {"messageStop": {"stopReason": "guardrail_intervened"}}
                    yield event

        with patch.object(strands_compact, "LocalCompletion", Stops):
            with self.assertRaises((ValueError, RuntimeError)):
                self.recipe()
        self.assertNotEqual(self.roles()[0][2], "ok")

    def test_a_role_without_exactly_one_agent_turn_is_refused(self):
        class Agentless:
            turns = []

            def __call__(self, role, system, content):
                return {"steps": []}

        call = s12_engine.traced_agent(Agentless(), Agentless(), "prefer-strands")
        with self.assertRaisesRegex(RuntimeError, "observed 0"):
            call("verify", "s", [])
        self.assertEqual(self.roles()[-1], ("verify", "strands-compact-agent", "unobserved", 0))

    def test_one_shared_deadline_stops_a_slow_runner(self):
        def slow(request):
            time.sleep(0.6)
            return default_answer("compose", request)

        self.use(compose=slow)
        real = ollama_local.settings

        def short(*, detailed=False):
            return dict(real(detailed=detailed), deadline=0.3, rescue_deadline=0.3)

        started = time.monotonic()
        with patch.object(ollama_local, "settings", short):
            with self.assertRaisesRegex(RuntimeError, "time budget"):
                self.recipe()
        self.assertLess(time.monotonic() - started, 4)
        self.assertNotIn("verify", self.requests())
        self.assertEqual(self.closed(), [1])


# --------------------------------------------------------------------------
# Photo results
# --------------------------------------------------------------------------

@NEEDS_SDK
class PhotoTests(_Offline):
    def check(self, **pan):
        self.use(rescue=json.dumps(dict(WET_PAN, **pan)))
        return local_pipeline.assess(HALWA_STEP, photo())

    def test_one_call_and_cleanup(self):
        self.assertEqual(self.check()["decision"], "continue")
        self.assertEqual(self.requests(), ["rescue"])
        self.assertEqual(self.closed(), [1])

    def test_valid_uncertain_answer_is_distinct_from_a_malformed_one(self):
        valid = self.check(match="unclear")
        self.assertEqual(valid["decision"], "uncertain")
        self.assertIn("does not clearly show", valid["reason"])
        self.assertEqual(self.roles()[-1][2:], ("ok", 1))
        malformed = {
            "missing field": json.dumps({k: v for k, v in WET_PAN.items() if k != "cue"}),
            "conflicting field": '{"cue": "yes", ' + json.dumps(WET_PAN)[1:],
            "value outside the schema": json.dumps(dict(WET_PAN, liquid="lots")),
            "truncated": (json.dumps(WET_PAN), "length"),
            "not JSON": "{vessel: pan",
        }
        for kind, reply in malformed.items():
            with self.subTest(kind=kind):
                self.use(rescue=reply)
                result = local_pipeline.assess(HALWA_STEP, photo())
                self.assertEqual(result["decision"], "uncertain")
                self.assertIn("unreadable", result["reason"])
                self.assertEqual(self.roles()[-1][2], "invalid")
        self.assertEqual(self.requests().count("rescue"), 1 + len(malformed))

    def test_unavailable_runner_raises_without_a_substitute(self):
        self.use(rescue=http_error(503))
        with self.assertRaises(RuntimeError):
            local_pipeline.assess(HALWA_STEP, photo())
        self.assertEqual(self.roles()[-1][2], "unavailable")
        self.assertEqual(self.closed(), [1])
        self.default.assert_not_called()

    def test_conservative_rules_still_apply(self):
        self.assertEqual(self.check(view="steam")["decision"], "uncertain")
        self.assertEqual(self.check(vessel="other")["decision"], "uncertain")  # glass bowl outside the pan check
        self.assertEqual(self.check(cue="yes", liquid="none", look="dry")["decision"], "uncertain")  # disagrees with description

    def test_photo_rejected_before_inference_never_starts_a_runner(self):
        self.assertEqual(local_pipeline.assess(HALWA_STEP, jpeg(100, 80))["decision"], "uncertain")
        self.assertEqual(self.open.calls, [])


# --------------------------------------------------------------------------
# Grounding: exact quotes, timestamps, quantities, fragments and chatter
# --------------------------------------------------------------------------

class GroundingRuleTests(unittest.TestCase):
    def test_fragment_detection(self):
        for text in ("you're going to make...", "you're going to make…", "Now add the onions and",
                     "अब मसाला डालकर चलाएँ और", "Ab pyaaz daal do aur", "We're going to do two cups of"):
            with self.subTest(text=text):
                self.assertTrue(s12_grounding.is_fragment(text))
        for text in ("Combine them.", "अब इसमें प्याज डाल दें।", "प्याज को सुनहरा होने तक भूनें", "Stir well!"):
            with self.subTest(text=text):
                self.assertFalse(s12_grounding.is_fragment(text))
        self.assertTrue(s12_grounding.is_fragment("Doesn't have to be really exact to", punctuated_transcript=True))
        self.assertFalse(s12_grounding.is_fragment("प्याज को सुनहरा होने तक भूनें", punctuated_transcript=True))

    def test_licensed_pasta_excerpt(self):
        segments = [dict(s, id=f"S{i}") for i, s in enumerate(PASTA["segments"], 1)]
        shown, fragments, dropped = s12_grounding.prepare(segments)
        by_start = {s["start"]: s for s in shown}
        ids = {s["start"]: s["id"] for s in segments}
        self.assertIn(ids[38.02], dropped)  # "two cups of" loses its ingredient at the segment boundary
        self.assertIn(ids[71.78], fragments)  # "you're going to make..."
        self.assertEqual(by_start[68.43]["text"], "Combine them.")
        for seg in shown:  # only whole sentences of the original, same id and times
            original = next(s for s in segments if s["id"] == seg["id"])
            self.assertEqual((seg["start"], seg["end"]), (original["start"], original["end"]))
            for sentence in s12_grounding.sentences(seg["text"]):
                self.assertIn(sentence, original["text"])


@NEEDS_SDK
class GroundingTests(_Offline):
    def test_pasta_fragment_is_flagged_and_no_command_is_invented(self):
        invented = "Make a well in the flour and pour in warm water."

        def compose(request):
            keys = [k for k in fields(request) if k != "title"]
            return json.dumps({"title": "Pasta", keys[0]: "Combine them.", **{k: invented for k in keys[1:]}})

        self.use(compose=compose)
        recipe = self.recipe()
        sent = prompt_text(next(r for r in self.open.runners[0].requests
                                if r["response_format"]["json_schema"]["name"] == "compose"))
        self.assertNotIn("two cups of", sent)  # quantity fragment withheld from the model
        self.assertNotIn("very great for pasta", sent)
        review = prompt_text(next(r for r in self.open.runners[0].requests
                                  if r["response_format"]["json_schema"]["name"] == "verify"))
        self.assertIn("context_data", review)
        self.assertIn("flour", review.lower())
        self.assertNotIn("two cups of", review.lower())
        starts = [e["at"] for s in recipe["steps"] for e in s["evidence"] if e["source"] == "speech"]
        self.assertEqual(starts, [68.43, 71.78])
        last = recipe["steps"][-1]
        self.assertNotIn(invented, json.dumps(recipe))
        self.assertEqual(last["instruction"], PASTA_TEXT[71.78])
        self.assertIn("cuts off", last["question"])
        for step in recipe["steps"]:
            speech = [e for e in step["evidence"] if e["source"] == "speech"]
            self.assertEqual(speech[0]["text"], PASTA_TEXT[speech[0]["at"]])  # exact original quote and time

    def test_english_chatter_is_not_summarised_and_evidence_is_original(self):
        chatter = "This looks so beautiful and smells amazing."
        obs = {"duration": 30, "frames": [], "segments": [
            {"start": 2.0, "end": 6.0, "text": f"{chatter} Now add the chopped onions."},
            {"start": 8.0, "end": 11.0, "text": "Stir them until they turn soft."}]}
        self.use(compose=lambda r: json.dumps({"title": "Onions", **{k: c for k, c in zip(
            [k for k in fields(r) if k != "title"], ("Add the chopped onions.", "Stir until soft."))}}))
        recipe = self.recipe(obs)
        compose = next(r for r in self.open.runners[0].requests
                       if r["response_format"]["json_schema"]["name"] == "compose")
        self.assertNotIn("beautiful", prompt_text(compose))
        self.assertEqual([s["instruction"] for s in recipe["steps"]], ["Add the chopped onions.", "Stir until soft."])
        self.assertEqual(recipe["steps"][0]["evidence"][0], {"source": "speech", "at": 2.0,
                                                             "text": obs["segments"][0]["text"]})
        self.assertNotIn("question", recipe["steps"][1])  # a complete sentence with a spoken cue is not flagged

    def test_hindi_fragments_chatter_and_quantities(self):
        segments = [
            {"start": 2.0, "end": 6.0, "text": "देखिए कितना सुंदर रंग आया है। अब इसमें प्याज डाल दें।"},
            {"start": 8.0, "end": 10.0, "text": "फिर इसमें दो चम्मच और"},
            {"start": 12.0, "end": 15.0, "text": "अब मसाला डालकर चलाएँ और"},
            {"start": 16.0, "end": 19.0, "text": "प्याज को सुनहरा होने तक भूनें"},
        ]
        recipe = self.recipe({"duration": 25, "frames": [], "segments": segments})
        steps = {e["at"]: s for s in recipe["steps"] for e in s["evidence"] if e["source"] == "speech"}
        self.assertEqual(sorted(steps), [2.0, 12.0, 16.0])  # the cut-off quantity is dropped
        self.assertEqual(steps[2.0]["instruction"], "अब इसमें प्याज डाल दें।")
        self.assertEqual(steps[2.0]["evidence"][0]["text"], segments[0]["text"])
        self.assertEqual(steps[12.0]["instruction"], segments[2]["text"])
        self.assertIn("अधूरा", steps[12.0]["question"])
        self.assertNotIn("अधूरा", steps[16.0].get("question", ""))

    def test_hinglish_fragment_gets_a_review_question(self):
        obs = {"duration": 20, "frames": [], "segments": [
            {"start": 1.0, "end": 4.0, "text": "Gajar ko thoda naram hone do."},
            {"start": 6.0, "end": 9.0, "text": "Ab pyaaz daal do aur"}]}
        self.use(compose=lambda r: json.dumps({"title": "Halwa", **{k: c for k, c in zip(
            [k for k in fields(r) if k != "title"], ("Soften the carrots.", "Add the onions and fry them golden."))}}))
        recipe = self.recipe(obs)
        last = recipe["steps"][-1]
        self.assertEqual(last["instruction"], "Ab pyaaz daal do aur")
        self.assertIn("cuts off", last["question"])
        self.assertNotIn("golden", json.dumps(recipe))

    def test_unsupported_quantities_and_rejected_steps_are_dropped(self):
        obs = {"duration": 20, "frames": [], "segments": [
            {"start": 1.0, "end": 4.0, "text": "Now add the chopped onions."},
            {"start": 6.0, "end": 9.0, "text": "Stir them until they turn soft."}]}

        def compose(request):
            keys = [k for k in fields(request) if k != "title"]
            return json.dumps({"title": "Onions", keys[0]: "Add two cups of onions.", keys[1]: "Stir until soft."})

        self.use(compose=compose)
        recipe = self.recipe(obs)
        self.assertEqual([s["instruction"] for s in recipe["steps"]], ["Stir until soft."])
        self.use(verify=lambda r: json.dumps({k: "no" for k in fields(r)}))
        with self.assertRaisesRegex(ValueError, "rejected"):
            self.recipe(obs)

    def test_logs_hold_metadata_only(self):
        with self.assertLogs("agents", level="INFO") as logs:
            self.recipe()
            local_pipeline.assess(HALWA_STEP, photo())
        text = "\n".join(logs.output).casefold()
        for private in ("pasta", "combine", "flour", "carrot", "milk", "/9j/"):
            self.assertNotIn(private, text)


# --------------------------------------------------------------------------
# Comparison command
# --------------------------------------------------------------------------

@NEEDS_SDK
class CompareTests(unittest.TestCase):
    def test_offline_comparison_is_labelled_mock(self):
        out = io.StringIO()
        with patch.dict(os.environ, LOCAL, clear=True), redirect_stdout(out):
            code = compare_main(["--offline"])
        text = out.getvalue()
        self.assertEqual(code, 0, text)
        self.assertIn("Not a live integration", text)
        self.assertNotIn("LIVE", text)
        for engine in ("auto", "prefer-strands", "strands-compact"):
            self.assertRegex(text, rf"MOCK .*engine={engine} ")
        self.assertRegex(text, r"engine=prefer-strands actual=strands-compact-agent fallback=- .*"
                               r"roles=observe:ok/1,compose:ok/1,verify:ok/1,rescue:ok/1 executed=4")
        self.assertRegex(text, r"engine=auto actual=compact .*roles=observe:ok/-")

    def test_rows_count_only_executed_roles_and_report_fallbacks(self):
        with patch.dict(os.environ, LOCAL, clear=True):
            row = run_offline_engine("prefer-strands", opener=FakeOpen(answer_with(compose=http_error())))
        self.assertEqual(row["executed"], ["observe", "rescue"])
        self.assertEqual(row["error"], "RuntimeError")
        self.assertEqual(row["runners_closed"], row["runners_started"])
        with patch.dict(os.environ, LOCAL, clear=True), \
                patch.object(ollama_local, "provider", return_value=FakeProvider()):
            row = run_offline_engine("prefer-strands", opener=FakeOpen(available=False))
        self.assertEqual(row["actual"], "default-strands-provider")
        self.assertIn(row["fallback"], ("verified-runner-unavailable", "unsupported-platform"))

    def test_live_comparison_skips_without_a_runtime(self):
        out, attempts = io.StringIO(), []
        env = {**LOCAL, "VIRASAT_OLLAMA_HOST": "http://127.0.0.1:9"}
        with patch.dict(os.environ, env, clear=True), no_network(attempts), redirect_stdout(out), \
                patch("subprocess.run", side_effect=AssertionError("a child run started")):
            code = compare_main(["--live"])
        self.assertEqual(code, 2, out.getvalue())
        self.assertIn("SKIP live comparison", out.getvalue())
        self.assertTrue(all(host == "127.0.0.1" for host, *_ in attempts))

    def test_a_mode_is_required(self):
        with redirect_stdout(io.StringIO()), patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
            compare_main([])


@unittest.skipUnless(os.environ.get("VIRASAT_S12_LIVE") == "1",
                     "live comparison is opt-in: set VIRASAT_S12_LIVE=1 and run alone; it starts local inference")
class LiveComparisonTests(unittest.TestCase):
    def test_prefer_strands_on_the_licensed_clip(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = compare_main(["--live", "--engines", "prefer-strands"])
        if code == 2:
            self.skipTest(out.getvalue().strip())
        self.assertEqual(code, 0, out.getvalue())


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    unittest.main()
