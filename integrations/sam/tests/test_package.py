"""Clean-package tests: stage the allowlisted package and import it with the
repository, site-packages and PYTHONPATH removed from the import path."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _support import EVENTS, REPO, SAM, expected

import prepare

PROBE = r"""
import json, sys
package, events, repo = sys.argv[1:4]
sys.path.insert(0, package)
norm = lambda p: p.replace("\\", "/").rstrip("/").lower()
assert norm(repo) not in [norm(p) for p in sys.path], sys.path
import app
results = {}
for name in json.loads(sys.argv[4]):
    with open(f"{events}/{name}.json", encoding="utf-8") as f:
        out = app.handler(json.load(f), None)
    results[name] = [out["statusCode"], json.loads(out["body"])]
import time
from virasat_sam import planner
now = int(time.time())
plan_req = {"version": 1, "jobId": "P" * 22, "operation": "check", "mode": None, "language": None,
            "size": 512, "seconds": None, "nonce": "q" * 43, "issuedAt": now, "expiresAt": now + 60}
plan_event = {"version": "2.0", "rawPath": "/api/local-jobs/plan", "requestContext": {"http": {"method": "POST"}},
              "headers": {"content-type": "application/json", "x-virasat": "1"},
              "body": json.dumps(plan_req), "isBase64Encoded": False}
out = app.handler(plan_event, None)
results["_plan"] = [out["statusCode"], json.loads(out["body"])]
import core
results["_core"] = core.__file__
results["_modules"] = sorted(m for m in sys.modules if m.split(".")[0] in
                             ("boto3", "botocore", "agents", "media", "requests", "urllib3", "numpy", "av"))
print(json.dumps(results))
"""


class CleanPackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="virasat-sam-pkg-")
        cls.out = Path(cls.tmp.name) / "package"
        prepare.stage(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_probe(self, names):
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        env.update(VIRASAT_ALLOW_CLOUD="0", AWS_EC2_METADATA_DISABLED="true", HF_HUB_OFFLINE="1",
                   OLLAMA_NO_CLOUD="1", PYTHONDONTWRITEBYTECODE="1")
        # -I: ignore PYTHON* variables and the current directory. -S: no site-packages.
        proc = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", PROBE, str(self.out), str(EVENTS),
                               str(REPO), json.dumps(names)],
                              cwd=self.tmp.name, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        return json.loads(proc.stdout)

    def test_manifest_is_exact_allowlist(self):
        files = prepare.verify(self.out)
        self.assertEqual(files, sorted(["app.py", "core.py", "virasat_sam/__init__.py",
                                        "virasat_sam/adapter.py", "virasat_sam/operations.py",
                                        "virasat_sam/planner.py"]))

    def test_events_against_clean_package(self):
        outcomes = expected()
        results = self.run_probe(sorted(outcomes))
        for name, outcome in outcomes.items():
            with self.subTest(name):
                self.assertEqual(results[name][0], outcome["package"])
        self.assertEqual(results["health"][1], {"status": "ok"})
        self.assertIn("unavailable", results["analyze-quick"][1]["error"])
        self.assertIn("unavailable", results["check-photo"][1]["error"])
        self.assertEqual(results["validate-consistent"][1]["status"], "consistent")
        self.assertEqual(Path(results["_core"]).resolve(), (self.out / "core.py").resolve())
        self.assertEqual(results["_modules"], [])
        # The staged planner works with the repository and site-packages excluded.
        self.assertEqual(results["_plan"][0], 200)
        self.assertEqual(results["_plan"][1]["plan"]["steps"][1], "core.check")
        self.assertEqual(prepare.verify(self.out)[0], "app.py")  # no stray bytecode written

    def test_verify_detects_extra_and_tampered_files(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "pkg"
            prepare.stage(out)
            (out / "notes.txt").write_text("x", encoding="utf-8")
            with self.assertRaises(SystemExit):
                prepare.verify(out)
            (out / "notes.txt").unlink()
            (out / "core.py").write_text("# changed\n", encoding="utf-8")
            with self.assertRaises(SystemExit):
                prepare.verify(out)

    def test_refuses_unsafe_destinations(self):
        for target in (REPO, REPO.parent, SAM, SAM / "src"):
            with self.assertRaises(SystemExit):
                prepare.stage(target)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "keep.txt").write_text("user data", encoding="utf-8")
            with self.assertRaises(SystemExit):
                prepare.stage(Path(d))
            self.assertTrue((Path(d) / "keep.txt").exists())

    def test_allowlist_excludes_private_material(self):
        for source, dest in prepare.ALLOWLIST:
            rel = source.resolve().relative_to(REPO).as_posix()
            self.assertTrue(rel == "core.py" or rel.startswith("integrations/sam/src/"), rel)
            self.assertTrue(dest.endswith(".py"))

    def test_default_build_dir_is_ignored(self):
        self.assertIn("build/", (SAM / ".gitignore").read_text(encoding="utf-8").split())
        self.assertTrue(prepare.DEFAULT_OUT.is_relative_to(SAM / "build"))


if __name__ == "__main__":
    unittest.main()
