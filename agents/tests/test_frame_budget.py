"""Offline tests for agents.frame_budget. Synthetic transcripts and the saved pasta observations; no images."""
import copy
import json
import unittest
from pathlib import Path

from agents.frame_budget import MAX_LIMIT, select_frames

ROOT = Path(__file__).resolve().parents[2]


def seg(start, end, text):
    return {"start": start, "end": end, "text": text}


def obs(segments, frame_times, duration=60):
    return {"duration": duration, "segments": segments,
            "frames": [{"at": t, "path": f"frame-{i}.jpg"} for i, t in enumerate(frame_times)]}


def times(frames):
    return [f["at"] for f in frames]


class Pasta(unittest.TestCase):
    def setUp(self):
        self.obs = json.loads((ROOT / "evaluation" / "pasta-75.json").read_text(encoding="utf-8"))

    def test_combining_step_wins(self):
        before = copy.deepcopy(self.obs)
        chosen = select_frames(self.obs)
        self.assertEqual(times(chosen), [68.5])
        self.assertIs(chosen[0], next(f for f in self.obs["frames"] if f["at"] == 68.5))  # original dict
        self.assertEqual(self.obs, before)                                                  # no mutation

    def test_larger_budget_adds_no_unsupported_frames(self):
        # Intro chatter, "a mix of semolina", measurements and silence support no frame.
        self.assertEqual(times(select_frames(self.obs, 6)), [68.5])


class Ranking(unittest.TestCase):
    def test_gesture_beats_equally_good_action(self):
        o = obs([seg(0, 2, "Ab gajar daal do."), seg(5, 7, "Isko aise hilao.")], [1, 6])
        self.assertEqual(times(select_frames(o)), [6])
        self.assertEqual(times(select_frames(o, 2)), [1, 6])  # chronological

    def test_gesture_without_verb_beats_spoken_measurement(self):
        o = obs([seg(0, 2, "Do chammach cheeni."), seg(4, 6, "Bas itni si cheeni.")], [1, 5])
        self.assertEqual(times(select_frames(o, 2)), [5])

    def test_short_action_beats_long_rambling_one(self):
        o = obs([seg(0, 9, "So now what we are going to do is add the grated carrots slowly into the pan with "
                          "the ghee that we heated earlier and keep going"),
                 seg(12, 13.2, "Mix well.")], [4, 12.5])
        self.assertEqual(times(select_frames(o)), [12.5])

    def test_visible_action_beats_waiting(self):
        o = obs([seg(0, 1.5, "Wait."), seg(3, 4.5, "Stir it.")], [1, 4])
        self.assertEqual(times(select_frames(o, 2)), [4])
        for text in ("Wait.", "Cook it.", "Serve hot."):  # not visibly testable on their own
            with self.subTest(text=text):
                self.assertEqual(select_frames(obs([seg(0, 1.5, text)], [1])), [])
        self.assertEqual(times(select_frames(obs([seg(0, 1.5, "Aise pakao.")], [1]))), [1])  # gesture counts

    def test_frame_inside_beats_frame_after(self):
        o = obs([seg(10, 11.5, "Combine them.")], [11, 12.5])
        self.assertEqual(times(select_frames(o)), [11])
        self.assertEqual(times(select_frames(o, 2)), [11, 12.5])  # 1 s after still counts

    def test_cut_off_speech_ranks_lower(self):
        o = obs([seg(0, 1.5, "Pour the milk..."), seg(3, 4.5, "Pour the milk.")], [1, 4])
        self.assertEqual(times(select_frames(o)), [4])

    def test_one_frame_per_segment_before_doubling_up(self):
        o = obs([seg(0, 1.5, "Stir it."), seg(5, 8, "Add the sugar.")], [0.5, 1.0, 6])
        self.assertEqual(times(select_frames(o, 2)), [0.5, 6])
        self.assertEqual(len(select_frames(o, 3)), 3)


class HindiAndHinglish(unittest.TestCase):
    def test_devanagari_action(self):
        o = obs([seg(0, 2, "अब गाजर डालें।"), seg(4, 6, "दूध मत डालना।")], [1, 5])
        self.assertEqual(times(select_frames(o, 2)), [1])

    def test_devanagari_gesture(self):
        o = obs([seg(0, 2, "घी डालो।"), seg(4, 6, "इतना घी डालो।")], [1, 5])
        self.assertEqual(times(select_frames(o)), [5])

    def test_until_clause_is_not_negation(self):
        o = obs([seg(0, 3, "Chalate rehna jab tak doodh sukh nahi jaata.")], [2])
        self.assertEqual(times(select_frames(o)), [2])

    def test_punctuation_free_hinglish(self):
        o = obs([seg(0, 2, "ab doodh daal do"), seg(2.5, 4, "aur chalate raho")], [1, 3])
        self.assertEqual(len(select_frames(o, 2)), 2)


class Exclusions(unittest.TestCase):
    def test_negated_directions(self):
        for text in ("Doodh mat daalna.", "Don't add the sugar yet.", "Stop stirring.",
                     "Pyaz daalo, mirch mat daalna.", "Stir without the lid."):
            with self.subTest(text=text):
                self.assertEqual(select_frames(obs([seg(0, 2, text)], [1])), [])

    def test_frame_inside_negation_is_excluded_even_near_a_positive_line(self):
        o = obs([seg(0, 1.5, "Add the milk."), seg(2, 4, "Cheeni mat daalna.")], [2.5])
        self.assertEqual(select_frames(o), [])

    def test_unrelated_and_measurement_only(self):
        for text in ("Thank you for watching.", "Hi, I'm cooking today.", "Do chammach cheeni.",
                     "We're going to do two cups of", "Kya aapne gajar daali?"):
            with self.subTest(text=text):
                self.assertEqual(select_frames(obs([seg(0, 2, text)], [1])), [])

    def test_long_pause_and_distant_frames(self):
        o = obs([seg(0, 2, "Stir the carrots.")], [4.5, 40])  # 2.5 s and 38 s after speech
        self.assertEqual(select_frames(o, 2), [])
        o = obs([seg(10, 12, "Stir the carrots.")], [8.5])   # 1.5 s before it starts
        self.assertEqual(select_frames(o), [])

    def test_no_speech_is_insufficient(self):
        self.assertEqual(select_frames(obs([], [1, 2, 3]), 3), [])
        self.assertEqual(select_frames(obs([seg(0, 2, "   ")], [1])), [])


class Inputs(unittest.TestCase):
    def test_empty_inputs(self):
        self.assertEqual(select_frames({}), [])
        self.assertEqual(select_frames(obs([seg(0, 2, "Stir.")], [])), [])
        self.assertEqual(select_frames(obs([seg(0, 2, "Stir.")], [1]), 0), [])

    def test_invalid_limits(self):
        o = obs([seg(0, 2, "Stir.")], [1])
        for limit in (-1, MAX_LIMIT + 1, 1.0, True, "1", None):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                select_frames(o, limit)
        self.assertEqual(len(select_frames(o, MAX_LIMIT)), 1)

    def test_malformed_observations(self):
        bad = [[], {"segments": "x", "frames": []}, obs([seg(2, 1, "Stir.")], [1]),
               obs([seg(0, 2, "Stir.")], [float("nan")]), {"segments": [], "frames": [{"path": "a.jpg"}]},
               {"segments": [{"start": 0, "end": 1, "text": 3}], "frames": []},
               obs([seg(0, 1, "Stir.")] * 301, [1]), obs([seg(0, 1, "Stir.")], list(range(97)))]
        for value in bad:
            with self.subTest(value=str(value)[:60]), self.assertRaises(ValueError):
                select_frames(value)

    def test_no_duplicates(self):
        o = obs([seg(0, 2, "Stir."), seg(0.5, 2.5, "Mix it.")], [1, 1])  # same time twice, two segments
        chosen = select_frames(o, 3)
        self.assertEqual(times(chosen), [1])
        self.assertIs(chosen[0], o["frames"][0])

    def test_deterministic(self):
        o = obs([seg(0, 2, "Stir it."), seg(4, 6, "Stir it.")], [1, 5])
        self.assertEqual(times(select_frames(o)), [1])  # equal scores: earlier frame
        self.assertEqual([select_frames(o) for _ in range(3)], [select_frames(o)] * 3)


if __name__ == "__main__":
    unittest.main()
