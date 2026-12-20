"""Sprint 14 session 2: spoken visual cues and the photo decisions they allow.

Every sentence, ingredient and model row here is invented. No photos,
recordings or model calls: the local model's JSON row is mocked, and the real
local checkpoint and photo functions run on it. Passing tests show that the
rules give these decisions for these rows. They do not measure how often a
real model describes a pan this way.
"""
import unittest
from unittest.mock import Mock, patch

import core
from agents import local_compact as compact, ollama_local, rescue
from agents.cues import spoken_cue
from agents.engine import DECISIONS
from agents.tests.helpers import FakeProvider, answer, photo


# ---------------------------------------------------------------- extraction

# (instruction, exact cue slice). English, Romanized Hinglish and Devanagari.
VISUAL = [
    ("Fry the onions until they turn translucent.", "until they turn translucent"),
    ("Boil the milk until the foam rises.", "until the foam rises"),
    ("Cook until the oil separates from the masala.", "until the oil separates from the masala"),
    ("Pyaaz ko halka sunehra hone tak bhuno", "halka sunehra hone tak"),
    ("jab tak pyaz sunehri na ho jaye tab tak bhuno", "jab tak pyaz sunehri na ho jaye"),
    ("Ghee daal ke bhuno jab tak ghee alag na ho jaye.", "jab tak ghee alag na ho jaye"),
    ("प्याज़ को हल्का सुनहरा होने तक भूनें।", "हल्का सुनहरा होने तक"),
    ("जब तक चाय में उबाल न आ जाए तब तक पकाएं।", "जब तक चाय में उबाल न आ जाए"),
    # Sprint 13 vocabulary had no word for foam or translucence in Hindi.
    ("chai mein jhaag aane tak ubalne do", "jhaag aane tak"),
    ("चाय में झाग आने तक उबालें।", "झाग आने तक"),
    ("प्याज़ पारदर्शी होने तक भूनें।", "प्याज़ पारदर्शी होने तक"),
    ("Pyaz ko pardarshi hone tak bhuno.", "pardarshi hone tak"),
]

# A time, smell, taste, replay request, hand motion or "like this" is not a
# visual endpoint. Neither is a hypothetical, a warning, a question or two cues.
NOT_VISUAL = [
    "das minute tak pakaiye",
    "पाँच मिनट तक पकाइए।",
    "Cook for 10 minutes.",
    "teen seeti aane tak pakaiye",
    "Cook until it smells nutty.",
    "jab tak khushboo na aaye tab tak bhuno",
    "Cook until it tastes right.",
    "jab tak swad theek na lage",
    "Video dobara dekho jab tak samajh na aaye",
    "Replay this part to see the stopping point.",
    "Aise haath se dabao.",
    "Press it with your palm like this.",
    "Jab aisa ho jaaye tab cheeni daalna.",
    "cook it like this until it looks like this",
    "If the onions turn golden, add the tomatoes.",
    "Agar pyaz sunehri ho jaye to tamatar daalo",
    "Don't add salt when the oil is smoking.",
    "When do the onions turn golden?",
    "Fry until golden and then cook until soft",
    "jhaag ke baare mein baad mein baat karenge",
]


class Extraction(unittest.TestCase):
    def test_visual_endpoints_are_exact_source_slices(self):
        for text, expected in VISUAL:
            with self.subTest(text=text):
                cue = spoken_cue(text)
                self.assertEqual(cue, expected)
                self.assertIn(cue, text)

    def test_nonvisual_hypothetical_and_ambiguous_speech_has_no_cue(self):
        for text in NOT_VISUAL:
            with self.subTest(text=text):
                self.assertIsNone(spoken_cue(text))

    def test_new_words_need_the_stopping_construction(self):
        # A bare mention of foam or clarity is not a stopping point.
        for text in ("Jhaag achha lagta hai.", "पारदर्शी बर्तन लीजिए।", "Pardarshi glass mein dalo."):
            with self.subTest(text=text):
                self.assertIsNone(spoken_cue(text))


# ---------------------------------------------------------------- decisions

class Photo(unittest.TestCase):
    """The real local checkpoint and photo path with a mocked model row."""

    def setUp(self):
        self.model = compact.CompactLocal(Mock(), ollama_local.settings())

    def check(self, instruction, category="texture", **row):
        cue, _ = compact._checkpoint(instruction, category)
        base = dict(view="clear", vessel="pan", match="yes", liquid="none", look="moist", cue="yes",
                    problem="none", ingredient="", appearance="")
        base.update(row)
        step = dict(instruction=instruction, cue=cue)
        with patch.object(self.model, "_ask", return_value=base), \
                patch.object(rescue, "prepare_photo", return_value=(b"jpeg", None)):
            result = core.validate_check(rescue.rescue_with(step, b"jpeg", self.model))
        self.assertIn(result["decision"], DECISIONS)
        return cue, result


PYAZ_HI = "प्याज़ को हल्का सुनहरा होने तक भूनें।"
PYAZ_JAB = "jab tak pyaz sunehri na ho jaye tab tak bhuno"
PYAZ_ROM = "Pyaaz ko halka sunehra hone tak bhuno"
GAJAR_HI = "जब तक गाजर नरम न हो जाए तब तक पकाइए।"
CHAI_HI = "जब तक चाय में उबाल न आ जाए तब तक पकाएं।"
WET = dict(liquid="pooling", look="wet")

# (label, instruction, model row, expected decision)
TABLE = [
    # Supported endpoints
    ("en translucent", "Fry the onions until they turn translucent.",
     dict(ingredient="onions", appearance="translucent pale slices"), "proceed"),
    ("hi golden", PYAZ_HI, dict(ingredient="onions", appearance="golden brown slices"), "proceed"),
    ("rom golden", PYAZ_ROM, dict(ingredient="onions", appearance="golden brown slices"), "proceed"),
    ("rom jab-tak golden", PYAZ_JAB, dict(ingredient="onions", appearance="golden brown slices"), "proceed"),
    ("hi soft", GAJAR_HI, dict(ingredient="carrots", appearance="soft orange pieces"), "proceed"),
    ("rom soft", "Ab gajar ko naram hone tak pakaiye.",
     dict(ingredient="carrots", appearance="soft orange pieces"), "proceed"),
    ("hi boil", CHAI_HI, dict(ingredient="tea", appearance="bubbling light brown", **WET), "proceed"),
    ("rom foam", "chai mein jhaag aane tak ubalne do",
     dict(ingredient="tea", appearance="foamy light brown", **WET), "proceed"),
    ("en milk foam", "Boil the milk until the foam rises.",
     dict(ingredient="milk", appearance="white foam rising", **WET), "proceed"),
    ("hi translucent", "प्याज़ पारदर्शी होने तक भूनें।",
     dict(ingredient="onions", appearance="translucent soft slices"), "proceed"),
    ("rom separated", "Ghee daal ke bhuno jab tak ghee alag na ho jaye.",
     dict(ingredient="ghee", appearance="ghee separated at the edges"), "proceed"),
    ("en alternatives", "Fry the onions until golden or light brown.",
     dict(ingredient="onions", appearance="light brown slices"), "proceed"),
    # Supported "not yet"
    ("rom not yet", PYAZ_JAB, dict(cue="no", ingredient="onions", appearance="pale, not golden yet"), "continue"),
    ("hi not yet", PYAZ_HI, dict(cue="no", ingredient="onions", appearance="not golden yet, pale"), "continue"),
    ("en not yet", "Fry the onions until they turn translucent.",
     dict(cue="no", ingredient="onions", appearance="white, not translucent yet"), "continue"),
    ("hi soft not yet", GAJAR_HI, dict(cue="no", ingredient="carrots", appearance="firm, not soft yet"),
     "continue"),
    # A described problem
    ("burnt", PYAZ_JAB, dict(cue="no", problem="burnt", ingredient="onions", appearance="charred black edges"),
     "correct"),
    # Inadequate or contradictory evidence
    ("wrong food right colour", PYAZ_HI, dict(ingredient="potatoes", appearance="golden brown cubes"),
     "uncertain"),
    ("right food wrong state", PYAZ_HI, dict(ingredient="onions", appearance="pale white raw slices"),
     "uncertain"),
    ("denied state", PYAZ_JAB, dict(ingredient="onions", appearance="not golden, pale"), "uncertain"),
    ("state seen but cue no", PYAZ_HI, dict(cue="no", ingredient="onions", appearance="golden brown slices"),
     "uncertain"),
    ("not-yet without reason", PYAZ_JAB, dict(cue="no", ingredient="onions", appearance="sliced onions"),
     "uncertain"),
    ("mixed foods, one seen", "jab tak pyaz aur gajar naram na ho jaye tab tak pakao",
     dict(ingredient="onions", appearance="soft pale slices"), "uncertain"),
    ("two states, one seen", "Cook the onions until soft and golden.",
     dict(ingredient="onions", appearance="soft pale slices"), "uncertain"),
    ("hi two states, one seen", "जब तक प्याज़ नरम और सुनहरा न हो जाए तब तक भूनें।",
     dict(ingredient="onions", appearance="soft pale slices"), "uncertain"),
    ("range, one end seen", "Fry the onions until light golden to brown.",
     dict(ingredient="onions", appearance="light golden slices"), "uncertain"),
    ("compound colour, one seen", "Cook the onions until golden brown.",
     dict(ingredient="onions", appearance="golden slices"), "uncertain"),
    ("compound colour seen", "Cook the onions until golden brown.",
     dict(ingredient="onions", appearance="golden brown slices"), "proceed"),
    # Known limit: "tel chhodna" (oil released) has no English equivalent here.
    ("hi oil release, no equivalent", "जब तक मसाला तेल न छोड़ दे तब तक भूनें।",
     dict(ingredient="oil", appearance="oil separated at the edges"), "uncertain"),
    ("hindi state, wrong english state", "jab tak tamatar naram na ho jaye",
     dict(ingredient="tomatoes", appearance="firm red pieces"), "uncertain"),
    ("contradictory liquid", CHAI_HI, dict(ingredient="tea", appearance="bubbling liquid", liquid="none",
                                           look="dry"), "uncertain"),
    ("blurry view", PYAZ_HI, dict(view="blurry", ingredient="onions", appearance="golden brown slices"),
     "uncertain"),
    ("blur in description", PYAZ_HI, dict(ingredient="onions", appearance="golden but blurred slices"),
     "uncertain"),
    ("bowl vessel", PYAZ_HI, dict(vessel="other", ingredient="onions", appearance="golden brown slices"),
     "uncertain"),
    ("bowl in description", PYAZ_HI, dict(ingredient="onions", appearance="golden slices in a bowl"),
     "uncertain"),
    ("unclear vessel", PYAZ_HI, dict(vessel="unclear", ingredient="onions", appearance="golden slices"),
     "uncertain"),
    ("problem unclear", PYAZ_HI, dict(problem="unclear", ingredient="onions", appearance="golden slices"),
     "uncertain"),
    ("cue unclear", PYAZ_HI, dict(cue="unclear", ingredient="onions", appearance="golden slices"), "uncertain"),
    ("stops sticking", "jab tak chipakna band na ho jaye tab tak chalao",
     dict(ingredient="dough", appearance="smooth golden dough"), "uncertain"),
    ("nahi kept conservative", "jab tak dal gal nahi jati",
     dict(ingredient="lentils", appearance="soft mushy yellow"), "uncertain"),
    # Nonvisual speech never authorizes a decision, whatever the row says.
    *[(f"nonvisual: {text}", text, dict(ingredient="onions", appearance="golden soft slices"), "uncertain")
      for text in NOT_VISUAL],
    *[(f"nonvisual no: {text}", text, dict(cue="no", ingredient="onions", appearance="not golden, pale"),
       "uncertain") for text in NOT_VISUAL[:8]],
]


class DecisionTable(Photo):
    def test_expected_decisions(self):
        for label, instruction, row, expected in TABLE:
            with self.subTest(label=label, instruction=instruction):
                cue, result = self.check(instruction, **row)
                self.assertEqual(result["decision"], expected, f"cue={cue!r} reason={result['reason']}")

    def test_no_unsupported_proceed_or_continue(self):
        for label, instruction, row, expected in TABLE:
            if expected in ("proceed", "continue"):
                continue
            with self.subTest(label=label):
                _, result = self.check(instruction, **row)
                self.assertNotIn(result["decision"], ("proceed", "continue"))


class DisplayedEvidence(Photo):
    def test_reason_quotes_the_model_and_retake_quotes_the_source(self):
        cue, result = self.check(PYAZ_HI, ingredient="onions", appearance="golden brown slices")
        self.assertEqual(cue, "हल्का सुनहरा होने तक")
        self.assertIn("“onions — golden brown slices”", result["reason"])
        self.assertNotRegex(result["reason"] + result["action"], r"(?i)safe|done\b|doneness|temperature")
        cue, result = self.check(PYAZ_HI, cue="unclear", ingredient="onions", appearance="golden slices")
        self.assertIn("हल्का सुनहरा होने तक", result["action"])  # untranslated source cue
        self.assertNotIn("golden", result["action"])

    def test_cue_text_is_not_rewritten(self):
        for text, expected in VISUAL:
            with self.subTest(text=text):
                self.assertEqual(compact._checkpoint(text, "texture")[0], expected)


class Negation(unittest.TestCase):
    def test_devanagari_letter_inside_a_word_is_not_a_negator(self):
        for cue in ("हल्का सुनहरा होने तक", "नरम होने तक", "सुनहरा बनने तक"):
            with self.subTest(cue=cue):
                self.assertIsNone(rescue._CUE_NEG.search(cue))
        for cue in ("जब तक चिपकना बंद न हो", "चिपकना नहीं चाहिए", "तेल मत डालो", "until it stops sticking"):
            with self.subTest(cue=cue):
                self.assertIsNotNone(rescue._CUE_NEG.search(cue))


class PlainTextPath(unittest.TestCase):
    """The provider-neutral rescue path uses the same rules."""

    def test_hindi_cue_with_english_description(self):
        step = dict(instruction=PYAZ_HI, cue="हल्का सुनहरा होने तक")
        reply = answer(view="clear", food="yes", match="yes", liquid="none", look="moist", cue="yes",
                       problem="none", seen="Onion slices in the pan look golden brown.")
        self.assertEqual(rescue.rescue_with(step, photo(), FakeProvider(rescue=reply))["decision"], "proceed")
        reply = answer(view="clear", food="yes", match="yes", liquid="none", look="moist", cue="yes",
                       problem="none", seen="Onion slices in the pan look pale and raw.")
        self.assertEqual(rescue.rescue_with(step, photo(), FakeProvider(rescue=reply))["decision"], "uncertain")

    def test_partial_or_prohibited_appearance_cannot_authorize_proceed(self):
        for cue in ("Soft and glossy", "नरम ना करें", "Soft and golden or brown"):
            with self.subTest(cue=cue):
                result = rescue.decide(dict(instruction="Stir the onions.", cue=cue),
                                       dict(view="clear", food="yes", match="yes", cue="yes",
                                            liquid="none", look="moist", problem="none",
                                            seen="onions in soft slices", _missing=[], _conflicts=[]))
                self.assertEqual(result["decision"], "uncertain")

    def test_english_boil_is_not_satisfied_by_bubbling_alone(self):
        # Unchanged English behaviour: a Hindi boil word may be seen as bubbling, "boils" must be said.
        step = dict(instruction="Heat the water.", cue="until the water boils")
        reply = answer(view="clear", food="yes", match="yes", liquid="pooling", look="wet", cue="yes",
                       problem="none", seen="Water in the pot with small bubbles.")
        self.assertEqual(rescue.rescue_with(step, photo(), FakeProvider(rescue=reply))["decision"], "uncertain")


if __name__ == "__main__":
    unittest.main()
