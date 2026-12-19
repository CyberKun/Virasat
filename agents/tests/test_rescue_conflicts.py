"""Sprint 4: contradictions between Cooking Rescue fields and the SEEN description.

Synthetic, hand-written replies only. They test the decision rules, not how
often a real model produces such answers.
"""
import unittest

import core
from agents import rescue
from agents.engine import DECISIONS
from agents.tests.helpers import DRY, HALWA_STEP, WET, FakeProvider, answer, demo_step, photo

S1 = demo_step("s1")  # "The shreds bend easily and look glossy."
ONIONS = {"instruction": "Fry the sliced onions.", "cue": "The onions turn golden at the edges."}  # non-halwa step


def edit(base, **change):
    fields = dict(line.split(": ", 1) for line in base["text"].strip().splitlines())
    fields.update({k.upper(): v for k, v in change.items()})
    return {"text": "\n".join(f"{k}: {v}" for k, v in fields.items()) + "\n", "truncated": False}


GLOSSY = answer(view="clear", food="yes", match="yes", liquid="none", look="moist", cue="yes", problem="none",
                seen="Soft, glossy carrot shreds coated in ghee.")
GOLDEN = answer(view="clear", food="yes", match="yes", liquid="none", look="moist", cue="yes", problem="none",
                seen="Onions turning golden at the edges in a little oil.")


class Base(unittest.TestCase):
    def run_check(self, reply, step=HALWA_STEP):
        result = core.validate_check(rescue.rescue_with(step, photo(), FakeProvider(rescue=reply)))
        self.assertIn(result["decision"], DECISIONS)
        return result

    def assertUncertain(self, reply, step=HALWA_STEP, reason=None, action=None):
        result = self.run_check(reply, step)
        self.assertEqual(result["decision"], "uncertain", result)
        if reason:
            self.assertIn(reason, result["reason"])
        if action:
            self.assertIn(action, result["action"])
        return result

    def assertDecision(self, reply, decision, step=HALWA_STEP):
        self.assertEqual(self.run_check(reply, step)["decision"], decision)


class ClearButObscured(Base):
    def test_steam_described(self):
        self.assertUncertain(edit(DRY, seen="Steam covers most of the pan."), action="steam")
        self.assertUncertain(edit(GLOSSY, seen="Glossy shreds seen through thick steam."), S1, action="steam")
        self.assertUncertain(edit(DRY, seen="A foggy view of thick carrots with a trail."), action="steam")

    def test_blur_dark_hidden_described(self):
        self.assertUncertain(edit(DRY, seen="A blurry photo of thick carrots with a trail."), action="steady")
        self.assertUncertain(edit(DRY, seen="Thick carrots in a poorly lit pan, trail visible."), action="light")
        self.assertUncertain(edit(GLOSSY, seen="Glossy shreds partly hidden by the spatula."), S1)
        self.assertUncertain(edit(GOLDEN, seen="Golden onions under heavy glare from the lamp."), ONIONS)

    def test_visible_steam_and_dark_colours_are_not_obscuring(self):
        self.assertDecision(edit(DRY, seen="Steam rises from thick carrots and the spatula leaves an open trail."),
                            "proceed")
        self.assertDecision(edit(GOLDEN, seen="Dark golden onions at the edges of the pan."), "proceed", ONIONS)


class NoFoodDescribed(Base):
    def test_positive_flags_but_empty_pan(self):
        for seen in ("An empty pan on the stove.", "No food, only a spatula resting in the pan.",
                     "A bare pan with a wooden spoon.", "Nothing is in the kadai."):
            with self.subTest(seen=seen):
                self.assertUncertain(edit(DRY, seen=seen))


class LiquidDisagreement(Base):
    def test_dry_claim_with_pooling_description(self):
        self.assertUncertain(edit(DRY, seen="Thick carrots, but milk pools at the edge of the pan."))
        self.assertUncertain(edit(GOLDEN, seen="Golden onions swimming in oil."), ONIONS)
        self.assertUncertain(edit(GLOSSY, look="dry", seen="Glossy shreds in a puddle of ghee."), S1)

    def test_wet_claim_with_dry_description(self):
        self.assertUncertain(edit(WET, seen="The pan looks dry around the shreds."))

    def test_pooling_and_dry_together(self):
        self.assertUncertain(edit(WET, look="dry"))

    def test_negated_absence_of_milk_still_valid(self):
        self.assertDecision(edit(DRY, seen="No milk is pooling and the carrots look thick."), "proceed")
        self.assertDecision(edit(DRY, seen="There is no liquid left and a trail stays open."), "proceed")
        self.assertDecision(WET, "continue")


class NegatedCues(Base):
    def test_negated_stopping_cue_on_non_reduction_step(self):
        no_longer = {"instruction": "Fry the onions.", "cue": "The onions no longer look raw."}
        self.assertUncertain(edit(GOLDEN, seen="Onions look soft and golden, not raw."), no_longer,
                             action="Compare your pan")
        hinglish = {"instruction": "Bhunte raho.", "cue": "Jab tak masala kachcha na lage."}
        self.assertUncertain(edit(GOLDEN, seen="Masala looks darker and cooked."), hinglish)
        hindi = {"instruction": "भूनते रहें।", "cue": "जब तक मसाला कच्चा नहीं लगे।"}
        self.assertUncertain(edit(GOLDEN, seen="Masala looks darker and cooked."), hindi)

    def test_negated_reduction_cue_still_uses_liquid_evidence(self):
        self.assertIn("without", HALWA_STEP["cue"])  # "...without milk rushing back."
        self.assertDecision(DRY, "proceed")
        self.assertDecision(WET, "continue")

    def test_description_negates_cue_while_cue_answer_is_yes(self):
        self.assertUncertain(edit(GLOSSY, seen="The shreds are not glossy yet."), S1, reason="says it is not")
        self.assertDecision(edit(GLOSSY, cue="no", seen="The shreds are not glossy yet."), "continue", S1)


class ProblemLabels(Base):
    def test_duplicate_or_mixed_problem_labels(self):
        self.assertUncertain({"text": DRY["text"] + "PROBLEM: burnt\n", "truncated": False})
        self.assertUncertain(edit(DRY, problem="burnt, stuck"))

    def test_problem_none_but_described(self):
        self.assertUncertain(edit(DRY, seen="Thick carrots sticking to the base of the pan."))
        self.assertUncertain(edit(GOLDEN, seen="Golden onions with charred black edges."), ONIONS)

    def test_problem_label_without_matching_description(self):
        self.assertUncertain(edit(DRY, problem="stuck", seen="The carrots are not stuck to the pan."))
        self.assertUncertain(edit(DRY, problem="burnt", seen="Carrots sticking to the base of the pan."))

    def test_genuine_sticking_and_burning(self):
        stuck = self.run_check(edit(DRY, cue="no", problem="stuck",
                                    seen="Carrots are sticking to the bottom of the pan."))
        self.assertEqual(stuck["decision"], "correct")
        burnt = self.run_check(edit(GOLDEN, cue="no", problem="burnt",
                                    seen="Onions are charred and black at the edges."), ONIONS)
        self.assertEqual(burnt["decision"], "correct")
        self.assertIn("Lower the heat", burnt["action"])


class GenericDescriptions(Base):
    def test_nouns_do_not_establish_readiness(self):
        for verdict in ("yes", "no"):
            self.assertUncertain(edit(GLOSSY, cue=verdict, seen="Carrot shreds in a pan."), S1)
            self.assertUncertain(edit(GOLDEN, cue=verdict, seen="Onions near the edges."), ONIONS)
        self.assertUncertain(edit(GOLDEN, cue="no"), ONIONS)

    def test_generic_text_is_not_evidence_for_a_visual_cue(self):
        for seen in ("Food in a pan.", "Cooking in progress on the stove.", "The food looks good.",
                     "A pan on a gas burner with a spoon."):
            with self.subTest(seen=seen):
                self.assertUncertain(edit(GLOSSY, seen=seen), S1, reason="does not mention")
                self.assertUncertain(edit(GLOSSY, cue="no", seen=seen), S1)

    def test_specific_descriptions_still_count(self):
        self.assertDecision(GLOSSY, "proceed", S1)
        self.assertDecision(edit(GLOSSY, cue="no", seen="Stiff, pale carrot shreds."), "continue", S1)
        self.assertDecision(GOLDEN, "proceed", ONIONS)
        devanagari = {"instruction": "गाजर भूनें।", "cue": "गाजर चमकदार दिखे।"}
        self.assertDecision(edit(GLOSSY, seen="चमकदार गाजर कड़ाही में।"), "proceed", devanagari)


class EmptyAnswers(Base):
    def test_no_text_at_all(self):
        for reply in ({"text": "", "truncated": True}, {"text": "", "truncated": False}, {"text": None}):
            with self.subTest(reply=reply):
                self.assertUncertain(reply, reason="no answer", action="Compare your pan")

    def test_partial_answer(self):
        self.assertUncertain({"text": "VIEW: clear\nFOOD: yes\n", "truncated": False}, reason="incomplete")


if __name__ == "__main__":
    unittest.main()
