"""Offline tests for agents.cues.spoken_cue. Every sentence here is synthetic."""
import unittest

from agents.cues import spoken_cue

# (instruction, expected cue). Expected values are literal slices of the input.
CUES = [
    # English
    ("Keep stirring until the milk stops pooling, then add the sugar.", "until the milk stops pooling"),
    ("Cook the onions until golden brown, about 5 minutes.", "until golden brown"),
    ("Stir till it thickens and coats the back of the spoon", "till it thickens and coats the back of the spoon"),
    ("Once the mustard seeds splutter, add curry leaves.", "Once the mustard seeds splutter"),
    ("When the oil shimmers and the seeds start to crackle add the onions",
     "When the oil shimmers and the seeds start to crackle"),
    ("Stir until the halwa leaves the sides of the kadhai", "until the halwa leaves the sides of the kadhai"),
    ("Knead until the dough is smooth and springs back.", "until the dough is smooth and springs back"),
    ("cook until it no longer sticks to the pan", "until it no longer sticks to the pan"),
    ("Simmer on low heat until the sauce thickens.", "until the sauce thickens"),
    # The command is negated, the cue is not: wait for the milk.
    ("Don't add the sugar until the milk stops pooling", "until the milk stops pooling"),
    # Romanised Hindi and Hinglish
    ("Ghee daal ke bhuno jab tak ghee alag na ho jaye.", "jab tak ghee alag na ho jaye"),
    ("Ab gajar ko naram hone tak pakaiye.", "naram hone tak"),
    ("masala tel chhodne tak bhunein", "masala tel chhodne tak"),
    ("jab pyaaz sunehri ho jaaye tab tamatar daalo", "jab pyaaz sunehri ho jaaye"),
    ("Onions ko golden hone tak fry karo", "golden hone tak"),
    ("jab tak milk thick na ho jaye stir karte raho", "jab tak milk thick na ho jaye"),
    ("doodh ubalne tak intezaar karo phir chai patti daalo", "doodh ubalne tak"),
    ("Sugar mat daalna jab tak doodh gaadha na ho jaye", "jab tak doodh gaadha na ho jaye"),
    ("Until the shreds turn glossy keep stirring", "Until the shreds turn glossy"),
    # Devanagari
    ("जब तक गाजर नरम न हो जाए तब तक पकाइए।", "जब तक गाजर नरम न हो जाए"),
    ("प्याज़ को सुनहरा होने तक भूनें।", "सुनहरा होने तक"),
    ("मसाला तेल छोड़ने तक भूनिए", "मसाला तेल छोड़ने तक"),
    ("जब दूध उबलने लगे तब चीनी डालें।", "जब दूध उबलने लगे"),
]

# Instructions with no observable stopping cue, or too ambiguous to pick one.
NO_CUE = [
    "Cook for 10 minutes.",                         # standalone duration
    "Cook until 10 minutes are up",                 # duration behind "until"
    "das minute tak pakaiye",                       # Hindi duration
    "teen seeti aane tak pakaiye",                  # whistle count is a duration
    "dhimi aanch par pakaiye",                      # heat setting only
    "Keep the flame on medium",                     # heat setting only
    "Jab aisa ho jaaye tab cheeni daalna.",         # "like this": no description
    "Bas itni si cheeni.",                          # vague quantity
    "thoda sa namak daal do",                       # vague quantity
    "When do I add the sugar?",                     # question
    "kab tak pakana hai",                           # question without punctuation
    "Cook until it is safe to eat.",                # unsafe claim
    "Cook until the chicken is cooked through",     # unsafe claim
    "Cook until done.",                             # "done" is not observable
    "Hello everyone welcome back to my channel",    # chatter
    "Add the chopped tomatoes.",                    # command, no cue
    "Stir once",                                    # "once" as a count
    "Don't add salt when the oil is smoking.",      # warning, not a go signal
    "Do not let it go until it turns black",        # burning is never a stopping cue
    "Fry until golden and then cook until soft",    # two cues: ambiguous
    "jab tel garam ho jaye to jeera daalo",         # "garam" is not a visible change
    "aur fir ham log",                              # fragment
    "",
]


class SpokenCueTest(unittest.TestCase):
    def test_extracts_literal_cues(self):
        for text, expected in CUES:
            with self.subTest(text=text):
                cue = spoken_cue(text)
                self.assertEqual(cue, expected)
                self.assertIn(cue, text)

    def test_abstains_without_an_observable_cue(self):
        for text in NO_CUE:
            with self.subTest(text=text):
                self.assertIsNone(spoken_cue(text))

    def test_every_result_is_a_contiguous_substring_and_shorter_when_isolable(self):
        for text, _ in CUES:
            cue = spoken_cue(text)
            start = text.find(cue)
            self.assertGreaterEqual(start, 0)
            self.assertEqual(text[start:start + len(cue)], cue)
            self.assertLess(len(cue), len(text.rstrip(".।")) + 1)
        # Command text around the cue is left out.
        self.assertNotIn("sugar", spoken_cue(CUES[0][0]))
        self.assertNotIn("bhuno", spoken_cue(CUES[10][0]))

    def test_keeps_negation_inside_the_cue(self):
        self.assertIn(" na ", spoken_cue("Ghee daal ke bhuno jab tak ghee alag na ho jaye."))
        self.assertIn(" न ", spoken_cue("जब तक गाजर नरम न हो जाए तब तक पकाइए।"))
        self.assertIn("no longer", spoken_cue("cook until it no longer sticks to the pan"))

    def test_preserves_case_script_and_spelling(self):
        self.assertEqual(spoken_cue("STIR UNTIL THE MILK STOPS POOLING"), "UNTIL THE MILK STOPS POOLING")
        # Nukta and spelling variants still match; the output keeps the original form.
        self.assertEqual(spoken_cue("मसाला तेल छोड़ने तक भूनिए"), "मसाला तेल छोड़ने तक")
        self.assertEqual(spoken_cue("jab tak doodh gadha na ho jaye"), "jab tak doodh gadha na ho jaye")

    def test_punctuation_free_speech(self):
        self.assertEqual(
            spoken_cue("phir gajar daalo aur jab tak gajar naram na ho jaye tab tak chalate raho"),
            "jab tak gajar naram na ho jaye",
        )
        self.assertEqual(
            spoken_cue("keep stirring until the milk stops pooling then add sugar"),
            "until the milk stops pooling",
        )

    def test_rejects_non_text_and_oversized_input(self):
        for value in (None, 42, "   ", "until golden " * 400):
            with self.subTest(value=str(value)[:20]):
                self.assertIsNone(spoken_cue(value))


if __name__ == "__main__":
    unittest.main()
