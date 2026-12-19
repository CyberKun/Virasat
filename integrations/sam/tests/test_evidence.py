"""Real offline evidence validation through core.validate. No model is involved."""
import copy
import json
import unittest

from _support import Adapter, body, load_event

import generate
from virasat_sam import operations


class EvidenceValidation(unittest.TestCase):
    def setUp(self):
        self.handler = Adapter(operations.load, deadline=5)

    def test_core_accepts_matching_synthetic_observations(self):
        import core
        self.assertIs(core.validate(copy.deepcopy(generate.RECIPE), generate.OBSERVATIONS)["sample"], False)

    def test_core_rejects_counterexample(self):
        import core
        with self.assertRaises(ValueError):
            core.validate(copy.deepcopy(generate.INVALID), generate.OBSERVATIONS)

    def test_endpoint_consistent(self):
        result = self.handler(load_event("validate-consistent"))
        self.assertEqual(result["statusCode"], 200)
        self.assertEqual(body(result)["status"], "consistent")
        self.assertIn("does not verify", body(result)["note"])
        self.assertEqual(set(body(result)), {"status", "scope", "note"})

    def test_endpoint_inconsistent_returns_status_only(self):
        result = self.handler(load_event("validate-inconsistent"))
        self.assertEqual(result["statusCode"], 422)
        self.assertEqual(body(result)["status"], "inconsistent")
        for leaked in ("Add two cups of sugar", "Synthetic simmer test", "Pour the water"):
            self.assertNotIn(leaked, result["body"])
        self.assertEqual(result["headers"]["Cache-Control"], "no-store")

    def test_each_mutation_is_rejected(self):
        mutations = {
            "quote not in transcript": lambda r, o: r["steps"][0]["evidence"][0].update(text="Something else"),
            "time outside segment": lambda r, o: r["steps"][0]["evidence"][0].update(at=6),
            "visual without frame": lambda r, o: r["steps"][1]["evidence"][1].update(at=11),
            "sample flag": lambda r, o: r.update(sample=True),
            "duplicate step id": lambda r, o: r["steps"][1].update(id="s1"),
            "empty evidence": lambda r, o: r["steps"][0].update(evidence=[]),
            "unknown source": lambda r, o: r["steps"][0]["evidence"][0].update(source="guess"),
            "duration too long": lambda r, o: o.update(duration=301),
            "missing segments": lambda r, o: o.pop("segments"),
            "steps not a list": lambda r, o: r.update(steps="s1"),
        }
        for name, mutate in mutations.items():
            with self.subTest(name):
                recipe, obs = copy.deepcopy(generate.RECIPE), copy.deepcopy(generate.OBSERVATIONS)
                mutate(recipe, obs)
                event = load_event("validate-consistent")
                event["body"] = json.dumps({"recipe": recipe, "observations": obs})
                result = self.handler(event)
                self.assertEqual(result["statusCode"], 422)
                self.assertEqual(body(result)["status"], "inconsistent")

    def test_malformed_requests(self):
        cases = ['{"recipe": {}}', "[]", "{bad", '{"recipe": [], "observations": {}}',
                 '{"recipe": {}, "observations": {"duration": NaN}}']
        for raw in cases:
            event = load_event("validate-consistent")
            event["body"] = raw
            self.assertEqual(self.handler(event)["statusCode"], 422, raw)
        event = load_event("validate-consistent")
        del event["headers"]["X-Virasat"]
        self.assertEqual(self.handler(event)["statusCode"], 403)
        event = load_event("validate-consistent")
        event["headers"]["Content-Type"] = "text/plain"
        self.assertEqual(self.handler(event)["statusCode"], 415)
        event = load_event("validate-consistent")
        event["body"] = " " * (256 * 1024 + 1)
        self.assertEqual(self.handler(event)["statusCode"], 413)

    def test_validation_does_not_touch_inference(self):
        def forbidden(*_a, **_k):
            raise AssertionError("inference must not run")
        from virasat_sam.adapter import Operations
        import core
        handler = Adapter(lambda: Operations(forbidden, forbidden, operations.validate, core.words))
        self.assertEqual(handler(load_event("validate-consistent"))["statusCode"], 200)


if __name__ == "__main__":
    unittest.main()
