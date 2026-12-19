from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from agents import draft
from agents.compact_vision import CompactVision
from agents.ollama_local import LocalModels, MotionModel, settings
from benchmark_pipeline import benchmark
from test_adaptive import observations


class PipelinePerformance(TestCase):
    def config(self):
        return dict(settings(), model_id="qwen3-vl:2b", host="http://127.0.0.1:11434",
                    timeout=90, motion_only=True, compact_pours=True, think=False)

    @patch("agents.compact_vision.CompactVision")
    @patch("agents.compact_vision.installation", return_value=("binary", "model"))
    @patch("agents.ollama_local.preflight")
    def test_reuse_and_cleanup(self, preflight, installation, helper):
        models = LocalModels(self.config())
        helper.return_value.predict.side_effect = ["Still", "Pouring"]
        self.assertEqual(models("observe").classify(b"image"), "Unclear")
        self.assertEqual(models("observe").classify(b"image"), "Pouring")
        models.close()
        preflight.assert_called_once()
        helper.return_value.start.assert_called_once()
        helper.return_value.close.assert_called_once()

    @patch("agents.compact_vision.CompactVision")
    @patch("agents.compact_vision.installation", return_value=("binary", "model"))
    @patch("agents.ollama_local.preflight")
    def test_failed_startup_falls_back_to_local_adapter(self, preflight, installation, helper):
        helper.return_value.start.side_effect = OSError("missing runner")
        models = LocalModels(self.config())
        model = models("observe")
        self.assertIsInstance(model, MotionModel)
        self.assertIsNone(model.compact)
        helper.return_value.close.assert_called_once()
        preflight.side_effect = RuntimeError("remote model")
        with self.assertRaises(RuntimeError):
            LocalModels(self.config())("observe")
        helper.return_value.start.assert_called_once()

    def test_runner_rejects_truncation_and_arbitrary_text(self):
        helper = CompactVision()
        helper.client = Mock()
        answer = helper.client.post.return_value.json
        for reason, content in (("length", '"pouring"'), ("stop", '"pouring milk"')):
            answer.return_value = {"choices": [{"finish_reason": reason, "message": {"content": content}}]}
            with self.assertRaises(ValueError):
                helper.predict("image", "prompt", MotionModel.choices)

    def test_vision_timeout_retains_speech_and_closes_helper(self):
        with patch("agents.ollama_local.LocalModels") as models, \
                patch.object(draft, "_observe", side_effect=TimeoutError):
            result = draft.build(observations("Add sugar."), Path("."), detailed=True)
        models.return_value.close.assert_called_once()
        self.assertEqual(result["draft"], "vision-unavailable")
        self.assertEqual(result["steps"][0]["instruction"], "Add sugar.")

    def test_summary_does_not_include_speech(self):
        with patch("media.pipeline.extract", return_value=observations("Add sugar.")):
            result = benchmark("unused", mode="speech")
        self.assertEqual(result["steps"], 1)
        self.assertNotIn("sugar", str(result))
        self.assertIn("extract", result["phases"])
