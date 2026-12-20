"""Sprint 14: default Full recipe completeness and request-scoped runner cleanup.

Recipe tests run engine.build_recipe_with through CompactLocal with a fake
_ask and the real engine validator. Reliability tests replace every process,
socket, clock and HTTP boundary with local doubles. No model is launched.
"""
import subprocess
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

from agents import compact_vision, engine, local_compact as compact, ollama_local
from agents.s12_grounding import REVIEW

ENDPOINT = "What should this look like before moving on?"


def build(lines, compose, verify=None, times=None):
    """Return (recipe, roles asked, review payload prompt)."""
    model = compact.CompactLocal(Mock(), ollama_local.settings())
    times = times or [i * 3 for i in range(len(lines))]
    segments = [dict(start=t, end=t + 2, text=line) for t, line in zip(times, lines)]
    asked = []

    def ask(role, prompt, fields, tokens, image=None):
        asked.append((role, prompt))
        if role == "compose":
            return {key: compose.get(key, "-") for key in fields}
        return {key: (verify or {}).get(key, "yes") for key in fields}

    with patch.object(model, "_ask", side_effect=ask):
        recipe = engine.build_recipe_with(dict(duration=max(times) + 10, segments=segments, frames=[]),
                                          Path("."), model)
    return recipe, [role for role, _ in asked], asked[-1][1]


def quotes(recipe):
    return [[(e["at"], e["text"]) for e in s["evidence"]] for s in recipe["steps"]]


class Grounding(unittest.TestCase):
    def assert_quotes_unique(self, recipe):
        cited = [q for step in quotes(recipe) for q in step]
        self.assertEqual(len(cited), len(set(cited)), "one quote supports several claims")

    def test_summary_cannot_introduce_food_absent_from_its_source(self):
        lines = ["Stir the onions.", "Pour the milk.", "pyaaz ko bhoon lo"]
        compose = dict(title="Onions", S1="Stir the tomatoes", S2="Pour the milk and add sugar",
                       S3="Fry the tomatoes")
        recipe, roles, review = build(lines, compose)
        self.assertEqual(roles, ["compose", "verify"])
        self.assertEqual([s["instruction"] for s in recipe["steps"]], lines)
        self.assertEqual(quotes(recipe), [[(0, lines[0])], [(3, lines[1])], [(6, lines[2])]])
        self.assertNotIn("tomato", review)
        self.assertNotIn("sugar", review)

    def test_summary_using_the_same_food_or_an_alias_is_kept(self):
        # Unpunctuated, so the Sprint 13 fragment rule does not apply to the Hinglish line.
        lines = ["Stir the onions", "pyaz ko bhoon lo", "Mix well"]
        compose = dict(title="Onions", S1="Stir onions", S2="Fry the onions", S3="Mix well")
        recipe, _, _ = build(lines, compose)
        self.assertEqual([s["instruction"] for s in recipe["steps"]],
                         ["Stir onions", "Fry the onions", "Mix well"])

    def test_pronoun_is_not_resolved_from_ineligible_chatter(self):
        lines = ["This onion is from my garden, so lovely.", "Now add it to the pan."]
        recipe, _, review = build(lines, dict(title="Onions", S2="Add the onion to the pan"))
        step, = recipe["steps"]
        self.assertEqual(step["instruction"], lines[1])
        self.assertEqual(quotes(recipe), [[(3, lines[1])]])
        self.assertIn("Which ingredient", step["question"])
        self.assertNotIn("onion", review.split("draft_steps")[1])

    def test_named_food_with_pronoun_needs_no_referent_question(self):
        recipe, _, _ = build(["Add the onions and stir them until soft."],
                             dict(title="Onions", S1="Add the onions and stir until soft"))
        self.assertNotIn("question", recipe["steps"][0])

    def test_later_addition_with_colliding_summary_is_kept_with_its_own_quote(self):
        lines = ["Add salt.", "Stir the dal.", "Now add a little more salt."]
        compose = dict(title="Dal", S1="Add salt", S2="Stir the dal", S3="Add salt")
        recipe, _, _ = build(lines, compose, times=[5, 30, 60])
        self.assertEqual(quotes(recipe), [[(5, lines[0])], [(30, lines[1])], [(60, lines[2])]])
        self.assertEqual(recipe["steps"][2]["instruction"], lines[2])
        self.assert_quotes_unique(recipe)

    def test_identical_commands_at_different_times_stay_separate(self):
        lines = ["Add salt.", "Stir the dal.", "Add salt."]
        compose = dict(title="Dal", S1="Add salt", S2="Stir the dal", S3="Add salt")
        recipe, _, _ = build(lines, compose, times=[5, 30, 60])
        self.assertEqual([q[0][0] for q in quotes(recipe)], [5, 30, 60])
        self.assert_quotes_unique(recipe)

    def test_repeated_action_verdict_is_bound_to_its_timestamp(self):
        lines = ["नमक डालें।", "दाल चलाएं।", "नमक डालें।"]
        for rejected, kept in (("S1", [30, 60]), ("S3", [5, 30])):
            with self.subTest(rejected=rejected):
                recipe, _, _ = build(lines, dict(title="दाल", S1="amount", S2="texture", S3="amount"),
                                     verify={rejected: "no"}, times=[5, 30, 60])
                self.assertEqual([q[0][0] for q in quotes(recipe)], kept)

    def test_adjacent_decoder_repeat_is_still_collapsed(self):
        recipe, _, _ = build(["नमक डालें।"] * 2, dict(title="दाल", S1="amount", S2="amount"))
        self.assertEqual(len(recipe["steps"]), 1)

    def test_identical_hindi_commands_at_different_times_stay_separate(self):
        lines = ["नमक डालें।", "दाल चलाएं।", "नमक डालें।"]
        recipe, _, _ = build(lines, dict(title="दाल", S1="amount", S2="texture", S3="amount"),
                             times=[5, 30, 60])
        self.assertEqual([q[0][0] for q in quotes(recipe)], [5, 30, 60])

    def test_identical_hindi_repeat_is_not_merged_into_first_step(self):
        lines = ["नमक डालें।", "दाल चलाएं।", "नमक डालें।"]
        recipe, _, _ = build(lines, dict(title="दाल", S1="amount", S2="texture", S3="amount"),
                             times=[5, 30, 60])
        self.assertEqual(quotes(recipe)[0], [(5, lines[0])])
        self.assert_quotes_unique(recipe)

    def test_unsupported_review_still_removes_the_step(self):
        lines = ["Stir the onions.", "Pour the milk."]
        recipe, _, _ = build(lines, dict(title="X", S1="Stir the onions", S2="Pour the milk"),
                             verify=dict(S2="no"))
        self.assertEqual([s["instruction"] for s in recipe["steps"]], ["Stir the onions"])

    def test_split_instruction_keeps_each_quote_and_explicit_uncertainty(self):
        # Verification is same-ID only, so the two halves cannot be one step.
        lines = ["Add the chopped onions and", "stir until golden."]
        recipe, _, _ = build(lines, dict(title="Onions", S1="Add the chopped onions and fry",
                                         S2="Stir until golden"))
        first, second = recipe["steps"]
        self.assertEqual(first["instruction"], lines[0])
        self.assertEqual(first["question"], REVIEW["en"])
        self.assertEqual(second["cue"], "until golden")
        self.assertEqual(quotes(recipe), [[(0, lines[0])], [(3, lines[1])]])

    def test_dangling_quantity_continued_on_next_line_asks_for_amount(self):
        lines = ["Now add two cups of", "water and stir well.", "Cover the pot."]
        recipe, _, _ = build(lines, dict(title="X", S1="Add water", S2="Stir the water", S3="Cover the pot"))
        first, second = recipe["steps"]
        self.assertEqual(quotes(recipe), [[(3, lines[1])], [(6, lines[2])]])
        self.assertIn("cut off", first["question"])
        self.assertIn("How much", first["question"])
        self.assertNotIn("cut off", second.get("question", ""))
        self.assertFalse(engine.quantity_units(first["question"]))

    def test_dangling_quantity_before_a_new_sentence_is_not_attached(self):
        lines = ["This is delicious. Use two cups of", "Stir the onions."]
        recipe, _, _ = build(lines, dict(title="X", S1="This is delicious", S2="Stir the onions"))
        step, = recipe["steps"]
        self.assertNotIn("cut off", step.get("question", ""))

    def test_incomplete_hindi_ending_asks_the_cook(self):
        lines = ["प्याज भूनें।", "फिर इसमें मसाला डालेंगे और"]
        recipe, _, _ = build(lines, dict(title="सब्ज़ी", S1="texture", S2="amount"))
        self.assertEqual(recipe["steps"][1]["instruction"], lines[1])
        self.assertEqual(recipe["steps"][1]["question"], REVIEW["hi"])
        self.assertNotEqual(recipe["steps"][0].get("question"), REVIEW["hi"])

    def test_complete_time_or_trailing_location_is_not_a_cut(self):
        for text in ("प्याज भूनें दो मिनट तक", "नमक डाल रही हूँ इसमें", "दूध डाल दिया उसमें"):
            with self.subTest(text=text):
                recipe, _, _ = build([text], dict(title="सब्ज़ी", S1="preparation"))
                self.assertNotEqual(recipe["steps"][0].get("question"), REVIEW["hi"])

    def test_unfinished_hindi_clause_in_middle_does_not_claim_recording_ended(self):
        lines = ["नमक डालें और अब इसमें एक", "चम्मच तेल डालें।"]
        recipe, _, _ = build(lines, dict(title="दाल", S1="amount", S2="amount"))
        self.assertNotEqual(recipe["steps"][0].get("question"), REVIEW["hi"])
        self.assertIn("?", recipe["steps"][0].get("question", ""))

    def test_complete_hindi_negation_is_not_a_fragment(self):
        text = "प्याज डालें और आलू अभी मत डालना"
        recipe, _, _ = build([text], dict(title="सब्ज़ी", S1="amount"))
        self.assertEqual(recipe["steps"][0]["instruction"], text)
        self.assertNotIn("question", recipe["steps"][0])

    def test_romanized_incomplete_ending_keeps_sprint13_question(self):
        recipe, _, _ = build(["pyaaz bhoon lo", "phir masala daal do aur"],
                             dict(title="X", S1="Fry the onions", S2="Add masala and cook"))
        self.assertEqual(recipe["steps"][1]["instruction"], "phir masala daal do aur")
        self.assertEqual(recipe["steps"][1]["question"], REVIEW["en"])


class Questions(unittest.TestCase):
    def question(self, line, summary):
        recipe, _, _ = build([line], dict(title="X", S1=summary))
        return recipe["steps"][0].get("question", "")

    def test_unstated_amount_asks_how_much(self):
        for line, summary in (("Add a little salt.", "Add salt"), ("Add salt to taste.", "Add salt"),
                              ("thoda namak daalo", "Add salt")):
            with self.subTest(line=line):
                question = self.question(line, summary)
                self.assertIn("How much", question)
                self.assertNotIn(ENDPOINT, question)

    def test_stated_amount_does_not_answer_a_timing_question(self):
        question = self.question("Add 2 cups water and boil for some time.", "Add water and boil")
        self.assertIn("How long", question)
        self.assertNotIn("How much", question)

    def test_duration_is_not_an_ingredient_and_prohibition_is_not_a_setting(self):
        self.assertEqual(self.question("Cook for a bit.", "Cook it"), compact.TIMING)
        self.assertNotIn("What heat", self.question("Do not heat the pan.", "Do not heat the pan"))
        self.assertEqual(compact._checkpoint("थोड़ी देर पकाएं।", "amount"), compact.CHECKS["timing"])

    def test_distant_incomplete_measurement_is_not_linked(self):
        recipe, _, _ = build(["Now add two cups of", "water and stir well.", "Cover the pot."],
                             dict(title="X", S1="Add water", S2="Stir the water", S3="Cover the pot"),
                             times=[0, 30, 36])
        self.assertNotIn("cut off", recipe["steps"][0].get("question", ""))

    def test_vague_duration_asks_how_long(self):
        for line, summary in (("Cook the onions for a while.", "Cook the onions"),
                              ("thodi der pakao", "Cook it")):
            with self.subTest(line=line):
                self.assertIn("How long", self.question(line, summary))

    def test_stated_duration_is_not_asked_again(self):
        self.assertNotIn("How long", self.question("Boil the milk for 5 minutes.", "Boil the milk"))

    def test_unstated_heat_asks_for_heat(self):
        for line, summary in (("Keep it on the flame.", "Keep it on the flame"), ("Heat the oil.", "Heat the oil")):
            with self.subTest(line=line):
                self.assertIn("What heat", self.question(line, summary))
        self.assertNotIn("What heat", self.question("Fry the onions on medium heat.", "Fry the onions"))

    def test_spoken_cue_and_plain_step_are_unchanged(self):
        self.assertEqual(self.question("Stir the onions until golden.", "Stir the onions"), "")
        self.assertEqual(self.question("Stir the onions.", "Stir the onions"), ENDPOINT)

    def test_fragment_question_is_kept(self):
        recipe, _, _ = build(["Cook it for a while and then"], dict(title="X", S1="Cook it"))
        self.assertEqual(recipe["steps"][0]["question"], REVIEW["en"])

    def test_hindi_measurement_does_not_answer_timing(self):
        timing = compact.CHECKS["timing"]
        for text in ("दो कप पानी डालें और थोड़ी देर पकाएं।", "प्याज को थोड़ी देर पकाएं।"):
            for category in ("amount", "heat", "timing"):
                with self.subTest(text=text, category=category):
                    self.assertEqual(compact._checkpoint(text, category)[1], timing[1])

    def test_hindi_stated_time_and_amounts_are_unchanged(self):
        self.assertNotEqual(compact._checkpoint("पांच मिनट पकाएं।", "amount")[1], compact.CHECKS["timing"][1])
        self.assertEqual(compact._checkpoint("थोड़ा नमक डालें", "amount"), compact.CHECKS["amount"])
        self.assertIn("Bubbling", compact._checkpoint("चाय में उबाल आने देंगे", "timing")[0])

    def test_hindi_timing_question_survives_full_build(self):
        text = "दो कप पानी डालें और थोड़ी देर पकाएं।"
        recipe, _, _ = build([text], dict(title="पानी", S1="amount"))
        self.assertEqual(recipe["steps"][0]["question"], compact.CHECKS["timing"][1])
        self.assertEqual(quotes(recipe), [[(0, text)]])


# ------------------------------------------------------------------ reliability

def _cfg():
    return dict(ollama_local.settings(), host=ollama_local.DEFAULT_HOST, model_id=ollama_local.DEFAULT_MODEL,
                think=False, mode="native", timeout=60, num_ctx=8192)


class OpenModelCleanup(unittest.TestCase):
    def open(self, runner):
        import os
        stack = ExitStack()
        with patch.object(os, "name", "nt"), \
                patch.dict(os.environ, VIRASAT_COMPACT_VISION="1", VIRASAT_BRIEF="0"), \
                patch.object(ollama_local, "preflight", return_value={}), \
                patch.object(compact, "installation", return_value=("exe", "model")), \
                patch.object(compact, "CompactVision", return_value=runner):
            try:
                return compact.open_model(_cfg(), stack), stack
            except BaseException:
                stack.close()
                raise

    def test_unexpected_startup_error_closes_this_runner_and_propagates(self):
        for error in (RuntimeError("boom"), MemoryError(), KeyboardInterrupt()):
            runner = Mock()
            runner.start.side_effect = error
            with self.subTest(error=type(error).__name__), self.assertRaises(type(error)):
                self.open(runner)
            runner.close.assert_called_once()

    def test_expected_startup_failures_fall_back_after_one_close(self):
        import httpx
        for outcome in (False, OSError("spawn"), KeyError("data"), ValueError("json"),
                        httpx.ReadError("reset")):
            runner = Mock()
            runner.start.side_effect = None if outcome is False else outcome
            runner.start.return_value = False
            with self.subTest(outcome=repr(outcome)):
                model, stack = self.open(runner)
                self.assertIsNone(model)
                stack.close()
                runner.close.assert_called_once()

    def test_success_closes_once_when_the_request_ends(self):
        runner = Mock()
        runner.start.return_value = True
        model, stack = self.open(runner)
        self.assertIsInstance(model, compact.CompactLocal)
        runner.close.assert_not_called()
        stack.close()
        runner.close.assert_called_once()


class FakeProcess:
    def __init__(self, exit_code=None, hang=False):
        self.exit_code, self.hang = exit_code, hang
        self.terminated = self.killed = 0

    def poll(self):
        return self.exit_code

    def terminate(self):
        self.terminated += 1
        if not self.hang:
            self.exit_code = 1

    def kill(self):
        self.killed += 1
        self.exit_code = 1

    def wait(self, timeout=None):
        if self.exit_code is None:
            raise subprocess.TimeoutExpired("runner", timeout)
        return self.exit_code


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class CompactVisionLifecycle(unittest.TestCase):
    def start(self, process, *, health=None, alias=None, client_error=None, startup_limit=24, timeout=60):
        import httpx
        clock = FakeClock()
        client = MagicMock()
        state = {}

        def get(path, timeout=None):
            clock.now += 0.5
            if path == "/health":
                if health is not None:
                    raise health
                return Mock(is_success=True)
            reply = Mock()
            reply.json.return_value = {"data": [{"id": alias or state["alias"]}]}
            return reply
        client.get.side_effect = get

        def popen(args, **kw):
            state["alias"] = args[args.index("--alias") + 1]
            state["args"], state["kw"] = args, kw
            return process

        def make_client(**kw):
            state["client"] = kw
            if client_error:
                raise client_error
            return client

        runner = compact_vision.CompactVision()
        sock = MagicMock()
        sock.__enter__.return_value.getsockname.return_value = ("127.0.0.1", 54321)
        with patch.object(compact_vision.subprocess, "Popen", side_effect=popen), \
                patch.object(compact_vision.socket, "socket", return_value=sock), \
                patch.object(httpx, "Client", side_effect=make_client), \
                patch.object(compact_vision.time, "monotonic", clock.monotonic), \
                patch.object(compact_vision.time, "sleep", clock.sleep):
            try:
                result = runner.start("runner.exe", "model.gguf", timeout, startup_limit=startup_limit)
            except BaseException as exc:
                result = exc
        return runner, result, client, state, clock

    def test_success_uses_loopback_and_verifies_alias(self):
        process = FakeProcess()
        runner, ok, client, state, _ = self.start(process)
        self.assertIs(ok, True)
        args = state["args"]
        self.assertEqual(args[args.index("--host") + 1], "127.0.0.1")
        self.assertIn("--offline", args)
        self.assertEqual(state["client"]["base_url"], "http://127.0.0.1:54321")
        self.assertIs(state["client"]["trust_env"], False)
        self.assertIs(state["client"]["follow_redirects"], False)
        self.assertNotIn("LLAMA_ARG_HOST", state["kw"]["env"])
        runner.close()
        runner.close()
        self.assertEqual((process.terminated, process.killed), (1, 0))
        self.assertGreaterEqual(client.close.call_count, 1)

    def test_alias_mismatch_is_rejected(self):
        runner, ok, _, _, _ = self.start(FakeProcess(), alias="someone-else")
        self.assertIs(ok, False)

    def test_runner_exit_during_startup_is_reported_without_model_check(self):
        runner, ok, client, _, _ = self.start(FakeProcess(exit_code=3))
        self.assertIs(ok, False)
        client.get.assert_not_called()
        runner.close()

    def test_startup_deadline_is_bounded(self):
        import httpx
        runner, ok, client, _, clock = self.start(FakeProcess(), health=httpx.ConnectError("refused"),
                                                  startup_limit=24, timeout=20)
        self.assertIs(ok, False)
        self.assertLessEqual(clock.now - 100.0, 10 + 1.0)
        process = runner.process
        runner.close()
        self.assertEqual(process.terminated, 1)

    def test_partial_initialisation_closes_the_spawned_process(self):
        process = FakeProcess()
        runner, error, _, _, _ = self.start(process, client_error=RuntimeError("no client"))
        self.assertIsInstance(error, RuntimeError)
        self.assertIsNone(runner.client)
        runner.close()
        runner.close()
        self.assertEqual(process.terminated, 1)

    def test_unresponsive_runner_is_killed(self):
        process = FakeProcess(hang=True)
        runner, ok, client, _, _ = self.start(process)
        self.assertIs(ok, True)
        runner.close()
        self.assertEqual((process.terminated, process.killed), (1, 1))
        client.close.assert_called()

    def test_close_only_touches_its_own_resources(self):
        mine, other = FakeProcess(), FakeProcess()
        runner, _, _, _, _ = self.start(mine)
        neighbour, _, _, _, _ = self.start(other)
        runner.close()
        self.assertEqual((mine.terminated, other.terminated), (1, 0))
        neighbour.close()

    def test_close_before_start_is_safe(self):
        compact_vision.CompactVision().close()


if __name__ == "__main__":
    unittest.main()
