"""Real SAM planner handler, called in-process (no SAM CLI, container or HTTP)."""
import base64
import json
import time
import unittest

from _s12 import Ctx, plan_event
import s12_jobs
from virasat_sam import planner


def request(**changes):
    now = int(time.time())
    req = {"version": 1, "jobId": "A" * 22, "operation": "analyze", "mode": "full", "language": "hi",
           "size": 1024, "seconds": 75, "nonce": "n" * 43, "issuedAt": now, "expiresAt": now + 120}
    req.update(changes)
    return req


def call(req, **event_changes):
    body = req if isinstance(req, bytes) else s12_jobs.canonical(req)
    event = plan_event(body)
    event.update(event_changes)
    out = planner.handle(event, Ctx())
    return out["statusCode"], json.loads(out["body"])


class Allow(unittest.TestCase):
    def test_analyze_plan_is_bound_to_the_exact_request(self):
        req = request()
        status, doc = call(req)
        self.assertEqual(status, 200)
        self.assertEqual(doc["decision"], "allow")
        self.assertEqual(doc["binding"], s12_jobs.binding(req))
        self.assertEqual(doc["plan"]["steps"], s12_jobs.STEPS["analyze"])
        self.assertEqual(doc["plan"]["limits"], {"maxSeconds": 900, "maxResultBytes": 1024 * 1024})
        for key in ("jobId", "operation", "mode", "language", "size", "seconds", "nonce", "expiresAt"):
            self.assertEqual(doc["plan"][key], req[key])
        # In-process: no Lambda runtime variables, so the function name is absent.
        self.assertEqual(doc["issuer"], {"kind": "sam-local", "function": None, "requestId": "in-process-test"})

    def test_check_plan(self):
        status, doc = call(request(operation="check", mode=None, language=None, seconds=None))
        self.assertEqual(status, 200)
        self.assertEqual(doc["plan"]["steps"], s12_jobs.STEPS["check"])
        self.assertEqual(doc["plan"]["limits"]["maxSeconds"], 240)

    def test_host_verifies_a_real_planner_response(self):
        req = request()
        out = planner.handle(plan_event(s12_jobs.canonical(req)), Ctx())
        verified = s12_jobs.SamPlanner(transport=lambda b, t: None).verify(
            req, out["statusCode"], out["headers"]["Content-Type"], out["body"].encode())
        self.assertEqual(verified["issuer"]["kind"], "sam-local")

    def test_canonical_and_binding_match_the_host(self):
        for value in (request(), {"b": [1, None, "हिंदी"], "a": {"z": 1, "y": 2.5}}, [], "x"):
            self.assertEqual(planner.canonical(value), s12_jobs.canonical(value))
        self.assertEqual(planner.binding(request()), s12_jobs.binding(request()))
        self.assertEqual(planner.STEPS, s12_jobs.STEPS)
        self.assertEqual(planner.MODES, s12_jobs.MODES)

    def test_base64_body_is_accepted(self):
        body = base64.b64encode(s12_jobs.canonical(request())).decode()
        status, _ = call(b"{}", body=body, isBase64Encoded=True)
        self.assertEqual(status, 200)


class Deny(unittest.TestCase):
    def assertDenied(self, req, status=422, **event):
        got, doc = call(req, **event)
        self.assertEqual(got, status, doc)
        self.assertEqual(doc["decision"], "deny")
        self.assertEqual(set(doc), {"version", "decision", "error"})
        self.assertNotIn("n" * 43, json.dumps(doc))
        return doc

    def test_field_validation(self):
        now = int(time.time())
        cases = {
            "missing": {k: v for k, v in request().items() if k != "seconds"},
            "extra": dict(request(), path="C:/private/video.mp4"),
            "short id": request(jobId="abc"),
            "id chars": request(jobId="A" * 21 + "/"),
            "nonce": request(nonce="short"),
            "operation": request(operation="shell"),
            "mode": request(mode="cloud"),
            "language": request(language="en"),
            "check with mode": request(operation="check", mode="full", language=None, seconds=None),
            "zero size": request(size=0),
            "large size": request(size=200 * 1024 * 1024 + 1),
            "large check": request(operation="check", mode=None, language=None, seconds=None,
                                   size=8 * 1024 * 1024 + 1),
            "bool size": request(size=True),
            "float size": request(size=10.0),
            "long video": request(seconds=301),
            "zero seconds": request(seconds=0),
            "version": request(version=2),
            "bool version": request(version=True),
            "window long": request(issuedAt=now, expiresAt=now + 301),
            "window short": request(issuedAt=now, expiresAt=now + 5),
            "expired": request(issuedAt=now - 400, expiresAt=now - 200),
            "future": request(issuedAt=now + 120, expiresAt=now + 300),
            "not object": [1, 2],
        }
        for name, req in cases.items():
            with self.subTest(name):
                self.assertDenied(req)

    def test_event_validation(self):
        good = s12_jobs.canonical(request())
        self.assertDenied(b"{not json", 422)
        self.assertDenied(b'{"version": NaN}', 422)
        self.assertDenied(b"x" * (planner.MAX_BODY + 1), 413)
        self.assertDenied(good, 403, headers={"content-type": "application/json"})
        self.assertDenied(good, 415, headers={"content-type": "text/plain", "x-virasat": "1"})
        self.assertDenied(good, 404, rawQueryString="a=1")
        self.assertDenied(good, 404, rawPath="/api/local-jobs/other")
        self.assertDenied(good, 501, requestContext={"http": {"method": "GET"}})
        self.assertDenied(good, 400, body="%%%", isBase64Encoded=True)
        self.assertDenied(good, 413, body="")
        out = planner.handle("not an event")
        self.assertEqual(out["statusCode"], 400)


class Entry(unittest.TestCase):
    def test_app_routes_plan_path_to_planner_and_keeps_original_routes(self):
        import app
        out = app.handler(plan_event(s12_jobs.canonical(request())), Ctx())
        self.assertEqual(out["statusCode"], 200)
        health = {"version": "2.0", "rawPath": "/api/health", "requestContext": {"http": {"method": "GET"}}}
        self.assertEqual(json.loads(app.handler(health, None)["body"]), {"status": "ok"})


if __name__ == "__main__":
    unittest.main()
