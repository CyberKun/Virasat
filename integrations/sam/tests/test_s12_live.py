"""Opt-in live checks. They never run implicitly and never start anything.

VIRASAT_S12_SAM_LIVE=1 needs an already running SAM local API
(.\\integrations\\sam\\sam-local.ps1 start) on 127.0.0.1:VIRASAT_SAM_PORT (3001).
These tests talk to it over real loopback HTTP and check that the plan came from
the Lambda runtime: SAM sets AWS_LAMBDA_FUNCTION_NAME, the in-process tests do not.

VIRASAT_S12_REAL_INFERENCE=1 additionally runs the REAL core.check (and, when
VIRASAT_S12_VIDEO points at a narrated clip, the REAL core.analyze in Full mode)
on the host through LocalJobs, with the installed local models. Heavy: run one at
a time. The photo is a synthetic drawing made with Pillow; no personal data.
Each class includes an unavailable-SAM negative control that must not dispatch.
"""
import io
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from _s12 import FakeRequest, b64
from _support import REPO
import s12_jobs

LIVE = os.environ.get("VIRASAT_S12_SAM_LIVE") == "1"
INFER = os.environ.get("VIRASAT_S12_REAL_INFERENCE") == "1"
FUNCTION = "VirasatLocalFunction"


def _port():
    return s12_jobs.SamPlanner.from_env().port


def _reachable(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            return True
    except OSError:
        return False


def _closed_port():
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


def _require_sam(case):
    if not LIVE:
        case.skipTest("set VIRASAT_S12_SAM_LIVE=1 with sam-local.ps1 start already running")
    if not _reachable(_port()):
        case.skipTest(f"SAM local API not reachable on 127.0.0.1:{_port()} (start it with sam-local.ps1 start)")


class LiveSamPlanner(unittest.TestCase):
    def setUp(self):
        _require_sam(self)
        self.planner = s12_jobs.SamPlanner.from_env()

    def test_real_sam_issues_verified_plans_from_the_lambda_runtime(self):
        for args in (("analyze", "full", "hi", 4096, 60), ("check", None, None, 2048, None)):
            with self.subTest(args[0]):
                plan = self.planner.obtain(self.planner.metadata(s12_jobs.secrets.token_urlsafe(16), *args))
                self.assertEqual(plan["issuer"]["kind"], "sam-local")
                self.assertEqual(plan["issuer"]["function"], FUNCTION)
                self.assertTrue(plan["issuer"]["requestId"])
                print(f"\nLIVE SAM plan {args[0]}: requestId={plan['issuer']['requestId']} limits={plan['limits']}")

    def test_real_sam_denies_invalid_metadata(self):
        req = self.planner.metadata(s12_jobs.secrets.token_urlsafe(16), "analyze", "cloud", "auto", 10, None)
        with self.assertRaises(s12_jobs.PlanError) as ctx:
            self.planner.obtain(req)
        self.assertEqual(ctx.exception.key, "denied")

    def test_replayed_real_plan_is_refused(self):
        req = self.planner.metadata(s12_jobs.secrets.token_urlsafe(16), "check", None, None, 100, None)
        status, ctype, data = self.planner._transport(s12_jobs.canonical(req), self.planner.timeout)
        self.planner.verify(req, status, ctype, data)
        with self.assertRaises(s12_jobs.PlanError) as ctx:
            self.planner.verify(req, status, ctype, data)
        self.assertEqual(ctx.exception.detail, "replay")


class Counting:
    """Wraps the REAL core operations and counts calls. Not a fake: it delegates."""

    def __init__(self):
        sys.path.insert(0, str(REPO))
        import core
        from agents.draft import NoDirections
        self.core = core
        self.calls = []
        real = s12_jobs.HostOperations.from_core(core, NoDirections)
        self.ops = s12_jobs.HostOperations(analyze=self._wrap("analyze", real.analyze),
                                           check=self._wrap("check", real.check),
                                           words=real.words, no_directions=real.no_directions)

    def _wrap(self, name, fn):
        def call(*args, **kwargs):
            self.calls.append(name)
            return fn(*args, **kwargs)
        return call


def synthetic_jpeg() -> bytes:
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (320, 240), (40, 40, 44))
    draw = ImageDraw.Draw(img)
    draw.ellipse((50, 30, 270, 210), fill=(90, 90, 95))          # synthetic pan
    for i in range(14):
        x, y = 90 + (i * 37) % 140, 70 + (i * 23) % 100
        draw.ellipse((x, y, x + 22, y + 14), fill=(196, 140, 60))  # synthetic onion pieces
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85)
    return out.getvalue()


class LiveHostInference(unittest.TestCase):
    def setUp(self):
        _require_sam(self)
        if not INFER:
            self.skipTest("set VIRASAT_S12_REAL_INFERENCE=1 to run real local models on the host")
        try:
            self.real = Counting()
            self.jpeg = synthetic_jpeg()
        except ImportError as exc:
            self.skipTest(f"local inference dependency unavailable: {exc.name}")
        self.tmp = tempfile.TemporaryDirectory(prefix="virasat-s12-live-")
        self.addCleanup(self.tmp.cleanup)
        self.slot = threading.BoundedSemaphore(1)

    def jobs(self, planner):
        jobs = s12_jobs.LocalJobs(self.slot, self.real.ops, planner, tempdir=self.tmp.name,
                                  limits=s12_jobs.Limits(min_poll=0.5))
        self.addCleanup(jobs.shutdown, 30)
        return jobs

    def submit(self, jobs, path, body, headers):
        req = FakeRequest("POST", path, headers, body)
        jobs.handle(req)
        self.assertEqual(req.status, 202, req.json())
        return req.json()

    def wait(self, jobs, job, limit):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            req = FakeRequest("GET", "/api/local-jobs/" + job["id"], {s12_jobs.KEY_HEADER: job["key"]})
            jobs.handle(req)
            view = req.json()
            if not view.get("active", True):
                return view
            time.sleep(1)
        self.fail("live job did not finish in time")

    def photo_body(self):
        step = {"id": "s1", "instruction": "Fry the onions until golden.", "cue": "The onions look golden brown."}
        return json.dumps({"step": step, "jpeg": b64(self.jpeg)}).encode()

    def test_negative_control_unavailable_sam_runs_nothing(self):
        jobs = self.jobs(s12_jobs.SamPlanner(port=_closed_port(), timeout=3))
        job = self.submit(jobs, "/api/local-jobs/check", self.photo_body(), {"Content-Type": "application/json"})
        view = self.wait(jobs, job, 30)
        self.assertEqual((view["status"], view["code"]), ("failed", 503))
        self.assertEqual(self.real.calls, [])

    def test_real_photo_check_after_real_sam_plan(self):
        jobs = self.jobs(s12_jobs.SamPlanner.from_env())
        start = time.monotonic()
        job = self.submit(jobs, "/api/local-jobs/check", self.photo_body(), {"Content-Type": "application/json"})
        view = self.wait(jobs, job, 300)
        self.assertEqual(view["status"], "done", view)
        self.assertEqual(view["plan"]["function"], FUNCTION)
        self.assertEqual(self.real.calls, ["check"])
        self.real.core.validate_check(view["result"])
        print(f"\nLIVE photo check {time.monotonic() - start:.1f}s decision={view['result']['decision']} "
              f"requestId={view['plan']['requestId']}")

    def test_real_full_recipe_after_real_sam_plan(self):
        video = os.environ.get("VIRASAT_S12_VIDEO")
        if not video or not Path(video).is_file():
            self.skipTest("set VIRASAT_S12_VIDEO to a narrated clip (for example the licensed demo clip)")
        types = {".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime"}
        ctype = types.get(Path(video).suffix.lower())
        if not ctype:
            self.skipTest("VIRASAT_S12_VIDEO must be .mp4, .webm or .mov")
        jobs = self.jobs(s12_jobs.SamPlanner.from_env())
        start = time.monotonic()
        job = self.submit(jobs, "/api/local-jobs/analyze", Path(video).read_bytes(),
                          {"Content-Type": ctype, "X-Virasat-Mode": "full",
                           "X-Virasat-Language": os.environ.get("VIRASAT_S12_LANGUAGE", "auto")})
        view = self.wait(jobs, job, 900)
        self.assertEqual(view["status"], "done", view)
        self.assertEqual(view["plan"]["function"], FUNCTION)
        self.assertEqual(self.real.calls, ["analyze"])
        recipe = view["result"]
        self.assertIs(recipe["sample"], False)
        self.assertTrue(recipe["steps"] and all(s["evidence"] for s in recipe["steps"]))
        print(f"\nLIVE Full recipe {time.monotonic() - start:.1f}s steps={len(recipe['steps'])} "
              f"draft={recipe.get('draft')} requestId={view['plan']['requestId']}")
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
