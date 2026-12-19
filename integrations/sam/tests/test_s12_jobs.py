"""Host job manager. MOCKED TRANSPORT (FakeRequest) and SYNTHETIC operations.

The planner is the REAL planner code run in-process unless a test injects a
failing or rewritten response. One test uses the real http.client transport
against a closed loopback port as an unavailable-SAM negative control.
"""
import io
import json
import logging
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

from _s12 import (SYNTHETIC_CHECK, SYNTHETIC_JPEG, SYNTHETIC_RECIPE, FakeRequest, InProcessPlanner,
                  SyntheticOps, b64, wait_until)
import s12_jobs

VIDEO = b"\x00\x00\x00\x18ftypmp42SYNTHETIC-VIDEO" * 64


class NoDirections(ValueError):
    """SYNTHETIC stand-in for agents.draft.NoDirections."""


class Base(unittest.TestCase):
    limits = s12_jobs.Limits(min_poll=0.0)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="virasat-s12-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.slot = threading.BoundedSemaphore(1)
        self.ops = SyntheticOps()
        self.transport = InProcessPlanner()
        self.jobs = self.manager()

    def manager(self, ops=None, transport=None, limits=None, enabled=True, **planner):
        planner_obj = s12_jobs.SamPlanner(transport=transport or self.transport, **planner)
        jobs = s12_jobs.LocalJobs(self.slot, (ops or self.ops).operations((NoDirections,)), planner_obj,
                                  enabled=enabled, tempdir=self.tmp.name, limits=limits or self.limits)
        self.addCleanup(jobs.shutdown, 5)
        return jobs

    def call(self, method, path, body=b"", headers=None, jobs=None, **kw):
        req = FakeRequest(method, path, headers, body, **kw)
        handled = (jobs or self.jobs).handle(req)
        self.assertTrue(handled)
        self.assertEqual(req.sent["Cache-Control"], "no-store")
        self.assertNotIn("Access-Control-Allow-Origin", req.sent)
        return req.status, req.json()

    def analyze(self, body=VIDEO, mode="full", language="hi", jobs=None, **headers):
        h = {"Content-Type": "video/mp4", "X-Virasat-Mode": mode, "X-Virasat-Language": language}
        h.update(headers)
        return self.call("POST", "/api/local-jobs/analyze", body, h, jobs=jobs)

    def check(self, step=None, jpeg=SYNTHETIC_JPEG, jobs=None, raw=None):
        body = raw if raw is not None else json.dumps(
            {"step": step if step is not None else {"id": "s1", "cue": "Golden edges"}, "jpeg": b64(jpeg)}).encode()
        return self.call("POST", "/api/local-jobs/check", body, {"Content-Type": "application/json"}, jobs=jobs)

    def poll(self, job, key=None, jobs=None):
        return self.call("GET", "/api/local-jobs/" + job["id"], headers={s12_jobs.KEY_HEADER: key or job["key"]},
                         jobs=jobs)

    def cancel(self, job, key=None):
        return self.call("DELETE", "/api/local-jobs/" + job["id"], headers={s12_jobs.KEY_HEADER: key or job["key"]})

    def finish(self, job, jobs=None, timeout=5):
        out = {}

        def done():
            out["v"] = self.poll(job, jobs=jobs)[1]
            return not out["v"]["active"]
        self.assertTrue(wait_until(done, timeout), out)
        return out["v"]

    def free(self):
        if self.slot.acquire(False):
            self.slot.release()
            return True
        return False

    def leftovers(self):
        return list(self.root.iterdir())


class Disabled(Base):
    def test_disabled_routes_answer_404_and_others_pass_through(self):
        jobs = self.manager(enabled=False)
        for method, path in (("POST", "/api/local-jobs/analyze"), ("POST", "/api/local-jobs/check"),
                             ("GET", "/api/local-jobs/" + "A" * 22), ("DELETE", "/api/local-jobs/" + "A" * 22)):
            status, body = self.call(method, path, VIDEO, {"Content-Type": "video/mp4"}, jobs=jobs)
            self.assertEqual((status, body), (404, {"error": "Unknown route"}))
        for path in ("/api/analyze", "/api/check", "/api/health", "/api/demo"):
            self.assertFalse(jobs.handle(FakeRequest("POST", path)))
        self.assertEqual(self.ops.calls, [])
        self.assertEqual(self.transport.bodies, [])

    def test_from_env_requires_flag(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {"VIRASAT_SAM_JOBS": "0"}):
            self.assertFalse(s12_jobs.LocalJobs.from_env(self.slot, self.ops.operations()).enabled)
        with mock.patch.dict(os.environ, {"VIRASAT_SAM_JOBS": "1", "VIRASAT_SAM_PORT": "80"}):
            jobs = s12_jobs.LocalJobs.from_env(self.slot, self.ops.operations())
            self.assertTrue(jobs.enabled)
            self.assertEqual(jobs._planner.port, 3001)  # privileged or invalid ports fall back


class HappyPaths(Base):
    def test_analyze_requires_and_records_a_real_plan(self):
        status, job = self.analyze(**{"X-Virasat-Duration": "74.6"})
        self.assertEqual(status, 202)
        self.assertEqual(set(job), {"id", "key", "status"})
        self.assertRegex(job["id"], r"^[A-Za-z0-9_-]{22}$")
        self.assertRegex(job["key"], r"^[A-Za-z0-9_-]{43}$")
        view = self.finish(job)
        self.assertEqual(view["status"], "done")
        self.assertEqual(view["result"], SYNTHETIC_RECIPE)
        self.assertEqual(view["plan"], {"kind": "sam-local", "function": None, "requestId": "in-process-test"})
        self.assertEqual(self.ops.calls, [("analyze", "full", True, VIDEO)])
        # Metadata only: the planner never saw media, the capability or a path.
        sent = json.loads(self.transport.bodies[0])
        self.assertEqual(set(sent), {"version", "jobId", "operation", "mode", "language", "size", "seconds",
                                     "nonce", "issuedAt", "expiresAt"})
        self.assertEqual((sent["size"], sent["seconds"], sent["mode"], sent["language"]), (len(VIDEO), 75, "full", "hi"))
        raw = self.transport.bodies[0]
        self.assertNotIn(job["key"].encode(), raw)
        self.assertNotIn(b"SYNTHETIC-VIDEO", raw)
        self.assertNotIn(self.tmp.name.encode(), raw)
        self.assertTrue(wait_until(self.free))
        self.assertEqual(self.leftovers(), [])

    def test_check_job(self):
        status, job = self.check()
        self.assertEqual(status, 202)
        view = self.finish(job)
        self.assertEqual((view["status"], view["result"]), ("done", SYNTHETIC_CHECK))
        self.assertEqual(self.ops.calls, [("check", {"id": "s1", "cue": "Golden edges"}, SYNTHETIC_JPEG)])
        sent = json.loads(self.transport.bodies[0])
        self.assertEqual((sent["operation"], sent["mode"], sent["language"], sent["seconds"]),
                         ("check", None, None, None))
        self.assertNotIn(b"Golden", self.transport.bodies[0])

    def test_defaults_match_sync_route(self):
        status, job = self.call("POST", "/api/local-jobs/analyze", VIDEO, {"Content-Type": "video/webm; codecs=vp9"})
        self.assertEqual(status, 202)
        self.finish(job)
        self.assertEqual(self.ops.calls[0][1:3], ("quick", False))

    def test_remove_after_done_then_unknown(self):
        _, job = self.check()
        self.finish(job)
        self.assertEqual(self.cancel(job), (200, {"id": job["id"], "status": "removed"}))
        self.assertEqual(self.poll(job)[0], 404)

    def test_many_polls_execute_once(self):
        _, job = self.check()
        self.finish(job)
        for _ in range(20):
            self.assertEqual(self.poll(job)[1]["status"], "done")
        self.assertEqual(len(self.ops.calls), 1)
        self.assertEqual(len(self.transport.bodies), 1)


class SamRequired(Base):
    def assertNotDispatched(self, job, code, message_part):
        view = self.finish(job)
        self.assertEqual(view["status"], "failed")
        self.assertEqual(view["code"], code)
        self.assertIn(message_part, view["error"])
        self.assertNotIn("result", view)
        self.assertEqual(self.ops.calls, [])
        self.assertTrue(wait_until(self.free))
        self.assertEqual(self.leftovers(), [])

    def test_unavailable_planner_blocks_execution(self):
        jobs = self.manager(transport=InProcessPlanner(fail=ConnectionRefusedError()))
        _, job = self.analyze(jobs=jobs)
        self.jobs = jobs
        self.assertNotDispatched(job, 503, "planner unavailable")

    def test_real_http_transport_to_closed_loopback_port(self):
        # NEGATIVE CONTROL with the real http.client transport: nothing listens.
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        planner = s12_jobs.SamPlanner(port=port, timeout=2)
        self.jobs = s12_jobs.LocalJobs(self.slot, self.ops.operations(), planner, tempdir=self.tmp.name,
                                       limits=self.limits)
        _, job = self.analyze()
        self.assertNotDispatched(job, 503, "planner unavailable")

    def test_denied_plan_blocks_execution(self):
        deny = lambda s, c, d: (422, "application/json", b'{"version":1,"decision":"deny","error":"mode"}')
        self.jobs = self.manager(transport=InProcessPlanner(rewrite=deny))
        _, job = self.check()
        self.assertNotDispatched(job, 422, "rejected")

    def test_malformed_plan_through_manager(self):
        self.jobs = self.manager(transport=InProcessPlanner(rewrite=lambda s, c, d: (200, c, d.replace(b"core.", b"sh."))))
        _, job = self.analyze()
        self.assertNotDispatched(job, 502, "could not be verified")

    def test_planner_error_status(self):
        self.jobs = self.manager(transport=InProcessPlanner(rewrite=lambda s, c, d: (502, "text/html", b"<h1>bad</h1>")))
        _, job = self.analyze()
        self.assertNotDispatched(job, 503, "planner unavailable")


class PlanVerification(unittest.TestCase):
    """Direct SamPlanner.verify with the REAL planner response, then mutations."""

    def setUp(self):
        from virasat_sam import planner
        from _s12 import Ctx, plan_event
        self.sam = s12_jobs.SamPlanner(transport=lambda b, t: None)
        self.req = self.sam.metadata("B" * 22, "analyze", "full", "auto", 1000, 30)
        out = planner.handle(plan_event(s12_jobs.canonical(self.req)), Ctx())
        self.doc = json.loads(out["body"])

    def verify(self, doc=None, status=200, ctype="application/json", raw=None, req=None, sam=None):
        data = raw if raw is not None else json.dumps(doc if doc is not None else self.doc).encode()
        return (sam or self.sam).verify(req or self.req, status, ctype, data)

    def assertRefused(self, key, detail=None, **kw):
        with self.assertRaises(s12_jobs.PlanError) as ctx:
            self.verify(**kw)
        self.assertEqual(ctx.exception.key, key)
        if detail:
            self.assertIn(detail, ctx.exception.detail)

    def mutated(self, fn):
        doc = json.loads(json.dumps(self.doc))
        fn(doc)
        return doc

    def test_valid_plan_then_replay_is_refused(self):
        self.assertEqual(self.verify()["limits"]["maxSeconds"], 900)
        self.assertRefused("plan", "replay")

    def test_plan_for_another_job_is_refused(self):
        other = self.sam.metadata("C" * 22, "analyze", "full", "auto", 1000, 30)
        self.assertRefused("plan", "binding", req=other)

    def test_stale_plan_is_refused(self):
        late = s12_jobs.SamPlanner(transport=lambda b, t: None, wall=lambda: self.req["expiresAt"] + 1)
        self.assertRefused("plan", "stale", sam=late)

    def test_malformed_plans(self):
        def set_(path, value):
            def fn(doc):
                target = doc
                for p in path[:-1]:
                    target = target[p]
                target[path[-1]] = value
            return fn
        cases = {
            "binding": set_(["binding"], "0" * 64),
            "decision": set_(["decision"], "maybe"),
            "version": set_(["version"], True),
            "extra": set_(["extra"], 1),
            "plan extra": set_(["plan", "command"], "calc.exe"),
            "steps": set_(["plan", "steps"], ["core.analyze"]),
            "mode": set_(["plan", "mode"], "speech"),
            "size": set_(["plan", "size"], 1001),
            "seconds": set_(["plan", "seconds"], 30.0),
            "nonce": set_(["plan", "nonce"], "x" * 43),
            "job": set_(["plan", "jobId"], "D" * 22),
            "expiry": set_(["plan", "expiresAt"], self.req["expiresAt"] + 100),
            "limits": set_(["plan", "limits", "maxSeconds"], 99999),
            "limits type": set_(["plan", "limits", "maxResultBytes"], "1"),
            "issuer": set_(["issuer", "kind"], "remote"),
            "issuer long": set_(["issuer", "requestId"], "r" * 65),
        }
        for name, fn in cases.items():
            with self.subTest(name):
                self.assertRefused("plan", doc=self.mutated(fn))
        self.assertRefused("plan", raw=b"[]")
        self.assertRefused("plan", raw=b"not json")
        self.assertRefused("plan", raw=b'{"version": NaN}')
        self.assertRefused("plan", raw=b" " * (s12_jobs.MAX_PLAN_RESPONSE + 1))
        self.assertRefused("plan", ctype="text/html")
        self.assertRefused("planner", status=500)
        self.assertRefused("denied", status=422, doc={"version": 1, "decision": "deny", "error": "mode"})
        # A plan refused for a mutation does not consume the nonce; the genuine plan still verifies once.
        self.verify()


class InputValidation(Base):
    def test_sizes_and_types(self):
        big = io.BytesIO()
        cases = [
            (("POST", "/api/local-jobs/analyze", b"", {"Content-Type": "video/mp4",
                                                       "Content-Length": str(200 * 1024 ** 2 + 1)}), 413),
            (("POST", "/api/local-jobs/analyze", b"", {"Content-Type": "video/mp4", "Content-Length": "0"}), 413),
            (("POST", "/api/local-jobs/analyze", b"", {"Content-Type": "video/mp4", "Content-Length": "1e3"}), 413),
            (("POST", "/api/local-jobs/analyze", b"", {"Content-Type": "video/mp4"}), 413),
            (("POST", "/api/local-jobs/check", b"", {"Content-Type": "application/json",
                                                     "Content-Length": str(8 * 1024 ** 2 + 1)}), 413),
            (("POST", "/api/local-jobs/analyze", VIDEO, {"Content-Type": "video/x-msvideo"}), 415),
            (("POST", "/api/local-jobs/check", b"{}", {"Content-Type": "text/plain"}), 415),
            (("POST", "/api/local-jobs/analyze", VIDEO, {"Content-Type": "video/mp4", "X-Virasat-Mode": "cloud"}), 422),
            (("POST", "/api/local-jobs/analyze", VIDEO, {"Content-Type": "video/mp4", "X-Virasat-Language": "en"}), 422),
        ]
        for duration in ("nan", "inf", "301", "0", "-4", "abc", "1" * 17):
            cases.append((("POST", "/api/local-jobs/analyze", VIDEO,
                           {"Content-Type": "video/mp4", "X-Virasat-Duration": duration}), 422))
        for (method, path, body, headers), status in cases:
            with self.subTest(headers=headers):
                req = FakeRequest(method, path, headers, body, rfile=big if not body else None)
                self.jobs.handle(req)
                self.assertEqual(req.status, status, req.json())
        self.assertEqual(big.tell(), 0)  # oversize bodies are never read
        self.assertEqual(self.ops.calls, [])
        self.assertEqual(self.transport.bodies, [])
        self.assertTrue(self.free())
        self.assertEqual(self.leftovers(), [])

    def test_invalid_photo_bodies(self):
        bad = [
            b"{not json",
            json.dumps({"step": {"cue": "x"}}).encode(),
            json.dumps({"step": {"cue": "x"}, "jpeg": "%%%"}).encode(),
            json.dumps({"step": {"cue": "x"}, "jpeg": b64(b"GIF89a")}).encode(),
            json.dumps({"step": {"cue": "  "}, "jpeg": b64(SYNTHETIC_JPEG)}).encode(),
            json.dumps({"step": "s1", "jpeg": b64(SYNTHETIC_JPEG)}).encode(),
            b"[" * 100000 + b"]" * 100000,
        ]
        for raw in bad:
            with self.subTest(raw=raw[:30]):
                self.assertEqual(self.check(raw=raw)[0], 422)
        self.assertEqual(self.ops.calls, [])
        self.assertTrue(self.free())

    def test_truncated_upload_cleans_up(self):
        req = FakeRequest("POST", "/api/local-jobs/analyze", {"Content-Type": "video/mp4",
                                                              "Content-Length": str(len(VIDEO) + 10)},
                          rfile=io.BytesIO(VIDEO))
        self.jobs.handle(req)
        self.assertEqual(req.status, 400)
        self.assertEqual(req.connection.timeouts, [60.0])
        self.assertTrue(self.free())
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(self.jobs.snapshot(), [])


class OriginAndCapability(Base):
    def test_same_origin_loopback_only(self):
        cases = [
            ({"Origin": "http://evil.example"}, {}),
            ({"Origin": "null"}, {}),
            ({"Origin": "http://127.0.0.1:5173"}, {}),           # different port from Host
            ({"Sec-Fetch-Site": "cross-site"}, {}),
            ({"Sec-Fetch-Site": "same-site"}, {}),
            ({}, {"host": "evil.example:8765"}),                 # DNS rebinding
            ({}, {"host": "127.0.0.1.evil.example"}),
            ({}, {"host": "user@127.0.0.1:8765"}),
            ({}, {"client": "192.168.1.20"}),
        ]
        for headers, kw in cases:
            with self.subTest(headers=headers, kw=kw):
                h = {"Content-Type": "video/mp4", **headers}
                status, body = self.call("POST", "/api/local-jobs/analyze", VIDEO, h, **kw)
                self.assertEqual(status, 403, body)
        self.assertEqual(self.call("POST", "/api/local-jobs/analyze", VIDEO, {"Content-Type": "video/mp4"},
                                   x_virasat=False)[0], 403)
        # The Vite proxy keeps Host and Origin, so same-origin dev requests pass.
        ok = self.call("POST", "/api/local-jobs/check", json.dumps({"step": {"cue": "c"}, "jpeg": b64(SYNTHETIC_JPEG)}).encode(),
                       {"Content-Type": "application/json", "Origin": "http://127.0.0.1:5173",
                        "Sec-Fetch-Site": "same-origin"}, host="127.0.0.1:5173")
        self.assertEqual(ok[0], 202)
        self.finish(ok[1])
        self.assertEqual(len(self.ops.calls), 1)

    def test_wrong_or_missing_capability(self):
        _, job = self.check()
        self.finish(job)
        _, other = self.check()
        self.finish(other)
        for key in ("", "A" * 43, other["key"], job["key"] + "x", job["key"][:-1]):
            with self.subTest(key=key[:5]):
                status, body = self.call("GET", "/api/local-jobs/" + job["id"], headers={s12_jobs.KEY_HEADER: key})
                self.assertEqual((status, body), (404, {"error": "Unknown job"}))
        self.assertEqual(self.call("GET", "/api/local-jobs/" + job["id"])[0], 404)
        self.assertEqual(self.call("DELETE", "/api/local-jobs/" + job["id"],
                                   headers={s12_jobs.KEY_HEADER: other["key"]})[0], 404)
        # Capabilities in URLs are never accepted.
        self.assertEqual(self.call("GET", f"/api/local-jobs/{job['id']}?key={job['key']}")[0], 404)
        self.assertEqual(self.call("GET", "/api/local-jobs/../server.py", headers={s12_jobs.KEY_HEADER: job["key"]})[0], 404)
        self.assertEqual(self.call("PUT", "/api/local-jobs/" + job["id"], headers={s12_jobs.KEY_HEADER: job["key"]})[0], 404)
        self.assertEqual(self.poll(job)[1]["status"], "done")

    def test_poll_rate_and_count_limits(self):
        jobs = self.manager(limits=s12_jobs.Limits(min_poll=60, max_polls=1))
        _, job = self.check(jobs=jobs)
        self.assertEqual(self.poll(job, jobs=jobs)[0], 200)
        req = FakeRequest("GET", "/api/local-jobs/" + job["id"], {s12_jobs.KEY_HEADER: job["key"]})
        jobs.handle(req)
        self.assertEqual((req.status, req.sent.get("Retry-After")), (429, "1"))


class Concurrency(Base):
    def test_one_job_at_a_time_shared_with_sync_route(self):
        ops = SyntheticOps(block=True)
        self.jobs = self.manager(ops=ops)
        self.ops = ops
        status, job = self.analyze()
        self.assertEqual(status, 202)
        self.assertTrue(ops.started.wait(5))
        self.assertFalse(self.free())                      # sync /api/analyze would answer 409
        self.assertEqual(self.analyze()[0], 409)
        self.assertEqual(self.check()[0], 409)
        ops.release.set()
        self.assertEqual(self.finish(job)["status"], "done")
        self.assertTrue(wait_until(self.free))

    def test_sync_route_holding_slot_gives_409(self):
        self.assertTrue(self.slot.acquire(False))
        try:
            self.assertEqual(self.analyze(), (409, {"error": "One recording is already processing"}))
        finally:
            self.slot.release()
        self.assertEqual(self.leftovers(), [])

    def test_parallel_submissions(self):
        ops = SyntheticOps(block=True)
        self.jobs = self.manager(ops=ops)
        results, barrier = [], threading.Barrier(6)

        def go():
            barrier.wait()
            results.append(self.analyze()[0])
        threads = [threading.Thread(target=go) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        self.assertEqual(sorted(results), [202] + [409] * 5)
        ops.release.set()
        self.assertTrue(wait_until(lambda: all(not j["active"] for j in self.jobs.snapshot())))
        self.assertEqual(len(ops.calls), 1)
        self.assertTrue(wait_until(self.free))
        self.assertEqual(self.leftovers(), [])

    def test_record_limit_evicts_oldest_finished(self):
        self.jobs = self.manager(limits=s12_jobs.Limits(min_poll=0, max_records=2))
        first = self.check()[1]
        self.finish(first)
        second = self.check()[1]
        self.finish(second)
        third = self.check()[1]
        self.finish(third)
        self.assertEqual(self.poll(first)[0], 404)
        self.assertEqual(self.poll(third)[1]["status"], "done")


class Lifecycle(Base):
    def blocked(self, **limits):
        ops = SyntheticOps(block=True)
        self.ops = ops
        self.jobs = self.manager(ops=ops, limits=s12_jobs.Limits(min_poll=0, **limits))
        status, job = self.analyze()
        self.assertEqual(status, 202)
        self.assertTrue(ops.started.wait(5))
        return ops, job

    def test_cancel_while_planning_never_dispatches(self):
        transport = InProcessPlanner(block=True)
        self.jobs = self.manager(transport=transport)
        _, job = self.analyze()
        self.assertTrue(transport.started.wait(5))
        self.assertEqual(self.cancel(job), (202, {"id": job["id"], "status": "cancelling"}))
        self.assertEqual(self.poll(job)[1]["status"], "cancelled")
        transport.release.set()
        view = self.finish(job)
        self.assertEqual((view["status"], view["code"]), ("cancelled", 499))
        self.assertEqual(self.ops.calls, [])
        self.assertTrue(wait_until(self.free))
        self.assertEqual(self.leftovers(), [])

    def test_cancel_while_running_keeps_slot_and_inputs_until_stop(self):
        ops, job = self.blocked()
        video, folder = ops.files_seen[0]
        self.assertEqual(self.cancel(job)[0], 202)
        view = self.poll(job)[1]
        self.assertEqual((view["status"], view["active"]), ("cancelled", True))
        self.assertFalse(self.free())
        self.assertTrue(video.exists())
        self.assertEqual(self.cancel(job)[0], 202)        # still stopping, record kept
        ops.release.set()
        view = self.finish(job)
        self.assertEqual(view["status"], "cancelled")
        self.assertNotIn("result", view)                   # late result discarded
        self.assertFalse(folder.exists())
        self.assertTrue(wait_until(self.free))
        self.assertEqual(self.cancel(job)[1]["status"], "removed")

    def test_timeout_keeps_slot_until_worker_stops_then_discards_late_result(self):
        ops, job = self.blocked(time_limit={"analyze": 0.2, "check": 0.2})
        time.sleep(0.3)
        view = self.poll(job)[1]
        self.assertEqual((view["status"], view["active"], view["code"]), ("timeout", True, 504))
        self.assertFalse(self.free())
        self.assertTrue(ops.files_seen[0][0].exists())
        ops.release.set()
        view = self.finish(job)
        self.assertEqual(view["status"], "timeout")
        self.assertNotIn("result", view)
        self.assertTrue(wait_until(self.free))
        self.assertEqual(self.leftovers(), [])

    def test_timeout_detected_by_worker_without_polls(self):
        ops, job = self.blocked(time_limit={"analyze": 0.1, "check": 0.1})
        time.sleep(0.2)
        ops.release.set()
        self.assertTrue(wait_until(self.free))
        self.assertEqual(self.poll(job)[1]["status"], "timeout")

    def test_abandoned_job_discards_result(self):
        ops, job = self.blocked(abandon_after=0.1)
        time.sleep(0.2)
        ops.release.set()
        self.assertTrue(wait_until(self.free))
        view = self.poll(job)[1]
        self.assertEqual((view["status"], view["code"]), ("cancelled", 410))
        self.assertNotIn("result", view)

    def test_shutdown_refuses_new_jobs_and_waits(self):
        ops, job = self.blocked()
        self.assertEqual(self.jobs.shutdown(0.1), 1)
        self.assertFalse(self.free())
        self.assertEqual(self.check()[0], 503)
        ops.release.set()
        self.assertTrue(wait_until(self.free))
        self.assertEqual(self.jobs.shutdown(1), 0)
        self.assertEqual(self.poll(job)[1]["status"], "cancelled")
        self.assertEqual(self.leftovers(), [])

    def test_retention_removes_finished_records(self):
        self.jobs = self.manager(limits=s12_jobs.Limits(min_poll=0, retention=0.05))
        _, job = self.check()
        self.finish(job)
        time.sleep(0.1)
        self.assertEqual(self.poll(job)[0], 404)


class Results(Base):
    def run_with(self, ops, **limits):
        self.ops = ops
        self.jobs = self.manager(ops=ops, limits=s12_jobs.Limits(min_poll=0, **limits))
        _, job = self.analyze()
        return self.finish(job)

    def test_error_mapping(self):
        cases = [(NoDirections(), 422, "spoken"), (RuntimeError("model"), 503, "unavailable"),
                 (ImportError("x"), 503, "unavailable"), (ValueError("x"), 422, "Unable to verify"),
                 (KeyError("x"), 422, "Unable to verify"), (OSError("disk"), 500, "Processing failed")]
        for exc, code, text in cases:
            with self.subTest(exc=type(exc).__name__):
                view = self.run_with(SyntheticOps(raises=exc))
                self.assertEqual((view["status"], view["code"]), ("failed", code))
                self.assertIn(text, view["error"])
                self.assertTrue(wait_until(self.free))

    def test_result_size_and_type_bounds(self):
        big = dict(SYNTHETIC_RECIPE, title="x" * 5000)
        view = self.run_with(SyntheticOps(result=big), max_result={"analyze": 1024, "check": 1024})
        self.assertEqual((view["status"], view["code"]), ("failed", 500))
        view = self.run_with(SyntheticOps(result=["not", "a", "recipe"]))
        self.assertEqual((view["status"], view["code"]), ("failed", 422))
        view = self.run_with(SyntheticOps(result={"bad": float("nan")}))
        self.assertEqual(view["status"], "failed")

    def test_logs_never_contain_capability_media_or_nonce(self):
        with self.assertLogs("virasat.jobs", level="DEBUG") as logs:
            logging.getLogger("virasat.jobs").info("start")
            _, job = self.analyze()
            self.finish(job)
        text = "\n".join(logs.output)
        nonce = json.loads(self.transport.bodies[0])["nonce"]
        for secret in (job["key"], nonce, "SYNTHETIC-VIDEO", job["id"], self.tmp.name):
            self.assertNotIn(secret, text)


if __name__ == "__main__":
    unittest.main()
