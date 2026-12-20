"""Sprint 13 session 2: frame alignment and Cooking Rescue decisions.

Synthetic transcripts, frame times and hand-written model rows only. No
photos, recordings or model calls. These tests check selection and decision
rules; they say nothing about how often a real model produces such answers.
"""
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import core
from agents import draft, local_compact as compact, ollama_local, rescue
from agents.engine import DECISIONS
from agents.frame_budget import MAX_LIMIT, ranked_moments, select_frames
from agents.tests.helpers import FakeProvider, answer, photo

ROOT = Path(__file__).resolve().parents[2]


def seg(start, end, text):
    return {"start": start, "end": end, "text": text}


def obs(segments, frame_times):
    return {"duration": 60, "segments": segments,
            "frames": [{"at": t, "path": f"frame-{i}.jpg"} for i, t in enumerate(frame_times)]}


def times(frames):
    return [f["at"] for f in frames]


def pairs(o):
    return [(s["text"], f["at"]) for s, f in ranked_moments(o)]


# ---------------------------------------------------------------- frames

class Questions(unittest.TestCase):
    def test_question_mark_before_closing_quote_or_bracket(self):
        for text in ('Should I add the milk?"', "Add the milk?)", "Kya doodh daalein?” ", "Mix it?'"):
            with self.subTest(text=text):
                self.assertEqual(select_frames(obs([seg(0, 2, text)], [1])), [])
                self.assertEqual(pairs(obs([seg(0, 2, text)], [1])), [])

    def test_quoted_instruction_still_counts(self):
        self.assertEqual(times(select_frames(obs([seg(0, 2, '"Add the milk."')], [1]))), [1])


class NearProhibition(unittest.TestCase):
    def test_frame_closer_to_prohibition_than_to_action_is_excluded(self):
        # 0.3 s after "Add the milk", 0.2 s before "Cheeni mat daalna".
        o = obs([seg(0, 1.5, "Add the milk."), seg(2, 4, "Cheeni mat daalna.")], [1.8])
        self.assertEqual(select_frames(o), [])
        o = obs([seg(0, 2, "Don't add the sugar yet."), seg(3, 4, "Stir the milk.")], [2.2])
        self.assertEqual(select_frames(o), [])
        o = obs([seg(0, 2, "चीनी मत डालना।"), seg(3, 4, "दूध डालें।")], [2.2])
        self.assertEqual(select_frames(o), [])

    def test_frame_closer_to_action_or_equally_close_is_kept(self):
        o = obs([seg(0, 1.5, "Add the milk."), seg(3, 5, "Cheeni mat daalna.")], [1.8])
        self.assertEqual(times(select_frames(o)), [1.8])
        o = obs([seg(0, 2, "Cheeni mat daalna."), seg(3, 4, "Add the milk.")], [2.5])  # 0.5 s each way
        self.assertEqual(times(select_frames(o)), [2.5])

    def test_frame_inside_action_is_unaffected(self):
        o = obs([seg(0, 2, "Add the milk."), seg(2.5, 4, "Cheeni mat daalna.")], [1.9])
        self.assertEqual(times(select_frames(o)), [1.9])
        self.assertEqual(pairs(o), [("Add the milk.", 1.9)])


class DelayedCommentary(unittest.TestCase):
    def test_instruction_frame_beats_commentary_on_a_finished_action(self):
        o = obs([seg(0, 2, "Pour the oil."), seg(5, 7, "That's the oil I just poured.")], [3.5, 6])
        self.assertEqual(times(select_frames(o)), [3.5])
        self.assertEqual(times(select_frames(o, 2)), [3.5, 6])  # still a candidate
        for text in ("Maine doodh daal diya.", "मैंने दूध डाल दिया।", "We've already added the sugar."):
            with self.subTest(text=text):
                o = obs([seg(0, 2, "Stir the milk."), seg(5, 7, text)], [3.0, 6])
                self.assertEqual(times(select_frames(o)), [3.0])

    def test_commentary_alone_is_still_a_candidate(self):
        o = obs([seg(5, 7, "I just poured the oil.")], [6])
        self.assertEqual(times(select_frames(o)), [6])
        self.assertEqual(pairs(o), [("I just poured the oil.", 6)])

    def test_present_tense_and_plans_are_not_commentary(self):
        # Same wording except the tense marker: equal scores, so the earlier frame wins.
        for text in ("I just need to add the milk.", "We put the milk in now.", "Just add the milk."):
            with self.subTest(text=text):
                o = obs([seg(0, 2, text), seg(4, 6, text)], [1, 5])
                self.assertEqual(times(select_frames(o)), [1])
                o = obs([seg(0, 2, "Stir the milk."), seg(4, 6, text)], [1, 5])
                self.assertEqual(times(select_frames(o, 2)), [1, 5])


class Preserved(unittest.TestCase):
    def test_saved_pasta_selection_unchanged(self):
        import json
        saved = json.loads((ROOT / "evaluation" / "pasta-75.json").read_text(encoding="utf-8"))
        self.assertEqual(times(select_frames(saved)), [68.5])
        self.assertEqual(times(select_frames(saved, 6)), [68.5])

    def test_caps_order_identity_and_ties(self):
        segments = [seg(i * 3, i * 3 + 1.5, "Stir it.") for i in range(30)]
        o = obs(segments, [i * 3 + 0.5 for i in range(30)])
        chosen = select_frames(o, MAX_LIMIT)
        self.assertEqual(len(chosen), MAX_LIMIT)
        self.assertEqual(times(chosen), sorted(times(chosen)))
        self.assertTrue(all(any(c is f for f in o["frames"]) for c in chosen))
        self.assertEqual(times(select_frames(o)), [0.5])  # equal scores: earliest frame
        with self.assertRaises(ValueError):
            select_frames(o, MAX_LIMIT + 1)

    def test_multiple_actions_in_one_segment_use_one_frame_first(self):
        o = obs([seg(0, 3, "Add the milk and stir."), seg(5, 6.5, "Pour the ghee.")], [1, 2, 5.5])
        self.assertEqual(times(select_frames(o, 2)), [1, 5.5])

    def test_negated_hinglish_and_gesture_still_excluded(self):
        for text in ("Doodh nahi daalna.", "Aise mat karo.", "ऐसे मत चलाना।", "Never stir it like this."):
            with self.subTest(text=text):
                self.assertEqual(select_frames(obs([seg(0, 2, text)], [1])), [])


# ---------------------------------------------------------------- photos

class Photo(unittest.TestCase):
    def setUp(self):
        self.model = compact.CompactLocal(Mock(), ollama_local.settings())

    def check(self, step, **row):
        base = dict(view="clear", vessel="pan", match="yes", liquid="none", look="moist", cue="yes",
                    problem="none", ingredient="", appearance="")
        base.update(row)
        with patch.object(self.model, "_ask", return_value=base), \
                patch.object(rescue, "prepare_photo", return_value=(b"jpeg", None)):
            result = core.validate_check(rescue.rescue_with(step, b"jpeg", self.model))
        self.assertIn(result["decision"], DECISIONS)
        return result

    def decision(self, step, **row):
        return self.check(step, **row)["decision"]


CHAI = dict(instruction="Chai ko ubalne do.", cue="Chai foamy dikhe.")
PYAZ = dict(instruction="Pyaz bhuno.", cue="Pyaz golden ho jaye.")
ALOO = dict(instruction="Aloo bhuno.", cue="Aloo soft ho jaye.")
TEA = dict(instruction="Boil the tea.", cue="The tea looks foamy.")


class RomanizedPositives(Photo):
    def test_romanized_ingredient_matches_english_name(self):
        self.assertEqual(self.decision(CHAI, ingredient="tea", appearance="foamy light brown"), "proceed")
        self.assertEqual(self.decision(PYAZ, ingredient="onions", appearance="golden brown edges"), "proceed")
        self.assertEqual(self.decision(ALOO, ingredient="potatoes", appearance="soft golden cubes"), "proceed")
        self.assertEqual(self.decision(TEA, ingredient="chai", appearance="foamy light brown"), "proceed")

    def test_noun_dal_still_matches_lentils(self):
        step = dict(instruction="Dal ko pakao.", cue="Dal smooth dikhe.")
        self.assertEqual(self.decision(step, ingredient="lentils", appearance="smooth yellow"), "proceed")

    def test_continue_and_correct_still_need_described_evidence(self):
        self.assertEqual(self.decision(PYAZ, cue="no", ingredient="onions", appearance="not golden yet, pale"),
                         "continue")
        self.assertEqual(self.decision(PYAZ, cue="no", ingredient="onions", appearance="pale raw slices"),
                         "uncertain")  # nothing from the cue is described
        burnt = self.check(PYAZ, cue="no", problem="burnt", ingredient="onions", appearance="charred black edges")
        self.assertEqual(burnt["decision"], "correct")
        self.assertNotRegex(burnt["reason"] + burnt["action"], r"(?i)safe|doneness|temperature")


class RomanizedNegatives(Photo):
    def test_wrong_or_denied_food(self):
        self.assertEqual(self.decision(CHAI, ingredient="dough", appearance="foamy pale"), "uncertain")
        self.assertEqual(self.decision(CHAI, ingredient="no tea, just milk", appearance="foamy white"), "uncertain")
        self.assertEqual(self.decision(PYAZ, ingredient="tomatoes", appearance="golden"), "uncertain")

    def test_verbs_that_look_like_ingredient_names(self):
        for step in (dict(instruction="Pyaz dal do.", cue="Pyaz golden ho."),
                     dict(instruction="Pyaz daal do.", cue="Pyaz golden ho.")):
            with self.subTest(step=step["instruction"]):
                self.assertEqual(self.decision(step, ingredient="lentils", appearance="golden"), "uncertain")
                self.assertEqual(self.decision(step, ingredient="onions", appearance="golden"), "proceed")
        boil = dict(instruction="Doodh mein ubaal aata hai.", cue="Doodh bubbling ho.")
        self.assertEqual(self.decision(boil, ingredient="dough", appearance="bubbling pale"), "uncertain")

    def test_cue_target_takes_precedence_over_another_ingredient(self):
        step = dict(instruction="Stir onions and carrots.", cue="Carrots look soft.")
        self.assertEqual(self.decision(step, ingredient="onions", appearance="soft"), "uncertain")
        self.assertEqual(self.decision(step, ingredient="carrots", appearance="soft"), "proceed")
        step = dict(instruction="Gajar bhuno.", cue="Gajar soft ho.")
        self.assertEqual(self.decision(step, ingredient="carrots", appearance="soft"), "proceed")

    def test_milk_bubbling_is_not_a_request_to_reduce_to_dryness(self):
        step = dict(instruction="Boil the milk.", cue="The milk is bubbling.")
        self.assertEqual(self.decision(step, ingredient="milk", appearance="bubbling white",
                                       liquid="pooling", look="wet"), "proceed")
        self.assertEqual(self.decision(step, ingredient="milk", appearance="white"), "uncertain")

    def test_empty_obstructed_unrelated_and_ambiguous(self):
        cases = [dict(ingredient="none", appearance="empty pan"),
                 dict(ingredient="tea", appearance="foamy, partly hidden by the spoon"),
                 dict(ingredient="tea", appearance="foamy light brown", view="blurry"),
                 dict(ingredient="tea", appearance="foamy light brown", match="unclear"),
                 dict(ingredient="tea", appearance="foamy light brown", cue="unclear"),
                 dict(ingredient="tea", appearance="not foamy", cue="yes"),
                 dict(ingredient="tea", appearance="foamy light brown", problem="unclear")]
        for row in cases:
            with self.subTest(row=row):
                self.assertEqual(self.decision(CHAI, **row), "uncertain")

    def test_malformed_or_truncated_answer(self):
        with patch.object(self.model, "_ask", side_effect=ValueError("Incomplete local answer")), \
                patch.object(rescue, "prepare_photo", return_value=(b"jpeg", None)):
            self.assertEqual(rescue.rescue_with(CHAI, b"jpeg", self.model)["decision"], "uncertain")

    def test_devanagari_name_outside_alias_list_stays_uncertain(self):
        # Known limit: गाजर is not in the alias list, so an English "carrots" answer cannot match it.
        step = dict(instruction="गाजर भूनें।", cue="गाजर चमकदार दिखे।")
        self.assertEqual(self.decision(step, ingredient="carrots", appearance="glossy orange"), "uncertain")


class BowlBoundary(Photo):
    """The pan/pot contract stays: a bowl is never judged, however good the other answers look."""

    def test_vessel_conflicts_with_description(self):
        self.assertEqual(self.decision(TEA, vessel="pan", ingredient="tea",
                                       appearance="foamy in a glass bowl"), "uncertain")

    def test_bowl_or_unclear_vessel_is_uncertain(self):
        step = dict(instruction="Combine them.", cue="The pasta looks glossy.")
        for vessel in ("other", "unclear"):
            with self.subTest(vessel=vessel):
                result = self.check(step, vessel=vessel, ingredient="pasta", appearance="glossy yellow")
                self.assertEqual(result["decision"], "uncertain")
                self.assertIn("does not show food in a pan", result["reason"])
        self.assertEqual(self.decision(step, vessel="pan", ingredient="pasta", appearance="glossy yellow"),
                         "proceed")


class ReviewCues(Photo):
    """Draft review notes are not visual endpoints; an aligned action cannot meet them."""

    CUES = (draft.REPLAY,
            "A nearby frame also suggests this action. Check the video for the stopping point.",
            "Listen for what to stop or avoid before continuing.")

    def test_cues_are_the_ones_the_draft_writes(self):
        source = (ROOT / "agents" / "draft.py").read_text(encoding="utf-8")
        for cue in self.CUES[1:]:
            self.assertIn(f'"{cue}"', source)
        self.assertEqual(set(self.CUES), set(rescue._REVIEW_CUES))

    def test_compact_path_never_proceeds_or_continues(self):
        for cue in self.CUES:
            for verdict, appearance in (("yes", "pointing at the frame, soft golden"),
                                        ("no", "pointing, pale and stiff"), ("no", "nearby action, pale raw")):
                with self.subTest(cue=cue, verdict=verdict, appearance=appearance):
                    result = self.check(dict(instruction="Stir the onions.", cue=cue), cue=verdict,
                                        ingredient="onions", appearance=appearance)
                    self.assertEqual(result["decision"], "uncertain")
                    self.assertIn("no confirmed visual stopping point", result["reason"])

    def test_plain_text_path_never_proceeds_or_continues(self):
        for cue in self.CUES:
            for verdict, seen in (("yes", "Onions near the frame, pointing, soft and golden."),
                                  ("no", "Onions in a nearby action frame, pale and stiff.")):
                reply = answer(view="clear", food="yes", match="yes", liquid="none", look="moist", cue=verdict,
                               problem="none", seen=seen)
                with self.subTest(cue=cue, verdict=verdict):
                    step = dict(instruction="Stir the onions.", cue=cue)
                    result = rescue.rescue_with(step, photo(), FakeProvider(rescue=reply))
                    self.assertEqual(result["decision"], "uncertain")


if __name__ == "__main__":
    unittest.main()
