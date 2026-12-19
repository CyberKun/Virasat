"""Opt-in live check against a preconfigured loopback OpenSearch instance.

Skipped unless VIRASAT_OPENSEARCH_LIVE=1 and VIRASAT_OPENSEARCH_URL are set. Uses only the
synthetic fixture and a disposable virasat-s11-test-<random> index that it removes afterwards.
"""
from __future__ import annotations

import os
import unittest

import smoke


@unittest.skipUnless(os.environ.get("VIRASAT_OPENSEARCH_LIVE") == "1" and os.environ.get("VIRASAT_OPENSEARCH_URL"),
                     "No local OpenSearch configured (set VIRASAT_OPENSEARCH_LIVE=1 and VIRASAT_OPENSEARCH_URL); "
                     "real indexing remains unverified.")
class LiveLocalOpenSearch(unittest.TestCase):
    def test_synthetic_parity_on_a_disposable_index(self) -> None:
        transport = smoke.transport_from_env(os.environ.get("VIRASAT_OPENSEARCH_ALLOW_HTTP") == "1")
        report = smoke.run_smoke(transport)
        failed = [r for r in report["results"] if not r["ok"]]
        self.assertEqual(failed, [])
        self.assertTrue(report["dropped"], "the disposable index was not removed")


if __name__ == "__main__":
    unittest.main()
