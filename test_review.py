import unittest
from review_clip import nearest, render


class TimelineTests(unittest.TestCase):
    def test_prefers_frame_inside_phrase(self):
        row = {"start": 68.43, "end": 69.55}
        self.assertEqual(nearest(row, [{"at": 68.5}, {"at": 70}])["at"], 68.5)

    def test_unrelated_frame_is_omitted(self):
        self.assertIsNone(nearest({"start": 1, "end": 2}, [{"at": 6}]))

    def test_escapes_transcript(self):
        page = render([dict(text="<script>", start=1, end=2, frame_time=None)], [], "Test")
        self.assertNotIn("<script>", page)
        self.assertIn("No nearby frame", page)
