"""Direct handler tests. Inference is replaced by clearly labelled fakes."""
import json
import logging
import tempfile
import threading
import unittest
from pathlib import Path

from _support import Adapter, FakeOps, NoDirections, b64, body, expected, load_event



class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="virasat-sam-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.fake = FakeOps()
        self.handler = Adapter(self.fake.operations, deadline=5, tempdir=self.tmp.name)

    def leftovers(self):
        return list(self.root.iterdir())

    def assertNoStore(self, result):
        self.assertEqual(result["headers"]["Cache-Control"], "no-store")
        self.assertEqual(result["headers"]["Content-Type"], "application/json")
        self.assertIs(result["isBase64Encoded"], False)


class EventFiles(Base):
    def test_synthetic_events_match_expected_outcomes_with_fakes(self):
        for name, outcome in expected().items():
            with self.subTest(name):
                result = self.handler(load_event(name))
                self.assertEqual(result["statusCode"], outcome["fakes"])
                self.assertNoStore(result)
        self.assertEqual(self.leftovers(), [])

    def test_generator_reproduces_files(self):
        import generate
        events, outcomes = generate.build()
        self.assertEqual(outcomes, expected())
        for name, data in events.items():
            self.assertEqual(data, load_event(name))


class Routing(Base):
    def test_health_is_minimal_and_ignores_query(self):
        event = load_event("health")
        event["rawQueryString"] = "x=1"
        result = self.handler(event)
        self.assertEqual(body(result), {"status": "ok"})
        self.assertEqual(self.fake.calls, [])

    def test_unknown_get_and_method(self):
        event = load_event("health")
        event["rawPath"] = "/api/other"
        self.assertEqual(self.handler(event)["statusCode"], 404)
        event["requestContext"]["http"]["method"] = "PUT"
        self.assertEqual(self.handler(event)["statusCode"], 501)

    def test_post_header_checked_before_route_like_server(self):
        event = load_event("analyze-missing-header")
        event["rawPath"] = "/api/nowhere"
        self.assertEqual(self.handler(event)["statusCode"], 403)
        event["headers"]["X-Virasat"] = "1"
        self.assertEqual(self.handler(event)["statusCode"], 404)

    def test_post_query_string_is_unknown_route(self):
        event = load_event("analyze-quick")
        event["rawQueryString"] = "mode=full"
        self.assertEqual(self.handler(event)["statusCode"], 404)

    def test_headers_are_case_insensitive(self):
        event = load_event("analyze-quick")
        event["headers"] = {"CONTENT-TYPE": "Video/MP4; codecs=avc1", "x-VIRASAT": "1",
                            "X-VIRASAT-MODE": "speech"}
        result = self.handler(event)
        self.assertEqual(result["statusCode"], 200)
        self.assertEqual(self.fake.calls[0][3], "speech")
        self.assertFalse(self.fake.calls[0][4])

    def test_header_value_must_be_exactly_one(self):
        for value in ("0", "true", "1,1", "yes"):
            event = load_event("analyze-quick")
            event["headers"]["X-Virasat"] = value
            self.assertEqual(self.handler(event)["statusCode"], 403, value)

    def test_wrong_payload_version_or_shape(self):
        for event in (None, [], {"version": "1.0"}, {"version": "2.0"},
                      dict(load_event("health"), headers=["bad"])):
            self.assertEqual(self.handler(event)["statusCode"], 400)


class Analyze(Base):
    def test_happy_path_with_fake_and_cleanup(self):
        result = self.handler(load_event("analyze-quick"))
        self.assertEqual(result["statusCode"], 200)
        self.assertEqual(body(result)["title"], "FAKE adapter fixture")
        _, path, workdir, mode, hindi, data = self.fake.calls[0]
        self.assertEqual((mode, hindi), ("quick", True))
        self.assertEqual(data, b"synthetic bytes, not a decodable video")
        self.assertEqual(path.parent, workdir)
        self.assertFalse(workdir.exists())
        self.assertEqual(self.leftovers(), [])

    def test_default_mode_and_language(self):
        event = load_event("analyze-quick")
        del event["headers"]["X-Virasat-Mode"], event["headers"]["X-Virasat-Language"]
        self.handler(event)
        self.assertEqual(self.fake.calls[0][3:5], ("quick", False))

    def test_all_server_modes_and_media_types(self):
        for mode in ("speech", "quick", "detailed", "full"):
            for mime in ("video/mp4", "video/webm", "video/quicktime"):
                event = load_event("analyze-quick")
                event["headers"].update({"X-Virasat-Mode": mode, "Content-Type": mime})
                self.assertEqual(self.handler(event)["statusCode"], 200)

    def test_unsupported_media(self):
        for mime in (None, "", "application/json", "video/x-msvideo", "videomp4"):
            event = load_event("analyze-quick")
            if mime is None:
                del event["headers"]["Content-Type"]
            else:
                event["headers"]["Content-Type"] = mime
            self.assertEqual(self.handler(event)["statusCode"], 415, mime)
        self.assertEqual(self.fake.calls, [])

    def test_outer_plain_body_is_utf8(self):
        event = load_event("analyze-quick")
        event.update(body="plain", isBase64Encoded=False)
        self.assertEqual(self.handler(event)["statusCode"], 200)
        self.assertEqual(self.fake.calls[0][5], b"plain")

    def test_malformed_outer_base64(self):
        for bad in ("abc", "ab=c", "####", "\u00e9\u00e9\u00e9\u00e9"):
            event = load_event("analyze-quick")
            event["body"] = bad
            self.assertEqual(self.handler(event)["statusCode"], 400, bad)
        event = load_event("analyze-quick")
        event["isBase64Encoded"] = "yes"
        self.assertEqual(self.handler(event)["statusCode"], 400)
        self.assertEqual(self.fake.calls, [])

    def test_empty_or_missing_body_is_invalid_size(self):
        for value in (None, ""):
            event = load_event("analyze-quick")
            event["body"] = value
            self.assertEqual(self.handler(event)["statusCode"], 413)

    def test_oversize_rejected_before_decoding_or_processing(self):
        from virasat_sam import adapter
        limit = adapter.MAX_DECODED["/api/analyze"]
        event = load_event("analyze-quick")
        event["body"] = b64(b"\0" * (limit + 1))
        self.assertLessEqual(len(event["body"]), adapter.MAX_EVENT_BODY_CHARS + 4)
        self.assertEqual(self.handler(event)["statusCode"], 413)
        event["body"] = "A" * (adapter.MAX_EVENT_BODY_CHARS + 1)
        self.assertEqual(self.handler(event)["statusCode"], 413)
        event.update(body="A" * (adapter.MAX_EVENT_BODY_CHARS + 1), isBase64Encoded=False)
        self.assertEqual(self.handler(event)["statusCode"], 413)
        self.assertEqual(self.fake.calls, [])
        event = load_event("analyze-quick")
        event["body"] = b64(b"\0" * limit)
        self.assertEqual(self.handler(event)["statusCode"], 200)

    def test_limits_fit_synchronous_lambda_payload(self):
        from virasat_sam import adapter
        event = load_event("analyze-quick")
        event["body"] = "A" * adapter.MAX_EVENT_BODY_CHARS
        overhead = adapter.MAX_HEADER_CHARS * 2  # header JSON escaping upper bound
        size = len(json.dumps(event).encode()) + overhead
        self.assertLess(size, 6_000_000)
        for limit in adapter.MAX_DECODED.values():
            self.assertLessEqual(-(-limit // 3) * 4, adapter.MAX_EVENT_BODY_CHARS)

    def test_invalid_mode_and_language(self):
        for header, value in (("X-Virasat-Mode", "cloud"), ("X-Virasat-Mode", "QUICK"),
                              ("X-Virasat-Language", "en"), ("X-Virasat-Language", "HI")):
            event = load_event("analyze-quick")
            event["headers"][header] = value
            result = self.handler(event)
            self.assertEqual(result["statusCode"], 422)
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(self.leftovers(), [])

    def test_modes_match_core_and_server(self):
        import core
        from virasat_sam import adapter
        self.assertEqual(adapter.MODES, core.ANALYSIS_MODES)
        server = (Path(__file__).resolve().parents[3] / "server.py").read_text(encoding="utf-8")
        self.assertIn('language in ("auto", "hi")', server)
        self.assertIn('("video/mp4","video/webm","video/quicktime")', server)


class Failures(Base):
    def run_with(self, exc, event="analyze-quick", secret="SECRET-CONTENT-123"):
        def boom(*_):
            raise exc(secret) if exc is not NoDirections else exc()
        self.fake = FakeOps(analyze=boom, check=boom)
        self.handler = Adapter(self.fake.operations, deadline=5, tempdir=self.tmp.name)
        with self.assertLogs("virasat.sam", level="DEBUG") as logs:
            logging.getLogger("virasat.sam").debug("start")
            result = self.handler(load_event(event))
        self.assertNotIn(secret, result["body"])
        self.assertNotIn(secret, "\n".join(logs.output))
        self.assertNotIn("synthetic bytes", "\n".join(logs.output))
        self.assertNoStore(result)
        self.assertEqual(self.leftovers(), [])
        return result

    def test_status_mapping_and_cleanup(self):
        cases = [(RuntimeError, 503), (ImportError, 503), (ModuleNotFoundError, 503),
                 (ValueError, 422), (KeyError, 422), (TypeError, 422), (OverflowError, 422),
                 (RecursionError, 422), (NoDirections, 422), (OSError, 500), (ZeroDivisionError, 500)]
        for exc, status in cases:
            for event in ("analyze-quick", "check-photo"):
                with self.subTest(exc=exc.__name__, event=event):
                    result = self.run_with(exc, event)
                    self.assertEqual(result["statusCode"], status)
                    self.assertEqual(set(body(result)), {"error"})

    def test_503_text_is_truthful(self):
        result = self.run_with(RuntimeError)
        self.assertIn("unavailable", body(result)["error"])
        self.assertNotIn("recipe", result["body"].lower())

    def test_no_directions_message(self):
        result = self.run_with(NoDirections)
        self.assertIn("No clear spoken cooking directions", body(result)["error"])

    def test_operations_import_failure_is_503(self):
        def missing():
            raise ImportError("core")
        handler = Adapter(missing, deadline=5, tempdir=self.tmp.name)
        for name in ("analyze-quick", "check-photo", "validate-consistent"):
            self.assertEqual(handler(load_event(name))["statusCode"], 503, name)
        self.assertEqual(self.leftovers(), [])

    def test_unserializable_result_is_500(self):
        self.fake = FakeOps(analyze=lambda *_: {"bad": float("nan")})
        handler = Adapter(self.fake.operations, deadline=5, tempdir=self.tmp.name)
        with self.assertLogs("virasat.sam", level="ERROR"):
            self.assertEqual(handler(load_event("analyze-quick"))["statusCode"], 500)


class Bounded(Base):
    def test_timeout_busy_and_late_cleanup(self):
        release, entered = threading.Event(), threading.Event()
        seen = {}

        def slow(path, workdir):
            seen["workdir"] = workdir
            entered.set()
            release.wait(10)
            return {"title": "late", "sample": False, "steps": []}

        fake = FakeOps(analyze=slow)
        handler = Adapter(fake.operations, deadline=0.2, tempdir=self.tmp.name)
        with self.assertLogs("virasat.sam", level="ERROR"):
            result = handler(load_event("analyze-quick"))
        self.assertEqual(result["statusCode"], 504)
        self.assertTrue(entered.is_set())
        self.assertEqual(handler(load_event("check-photo"))["statusCode"], 409)
        release.set()
        for _ in range(100):
            if not seen["workdir"].exists():
                break
            threading.Event().wait(0.05)
        self.assertFalse(seen["workdir"].exists())
        for _ in range(100):
            if handler(load_event("health"))["statusCode"] == 200 and handler._slot.acquire(False):
                handler._slot.release()
                break
            threading.Event().wait(0.05)
        # The 200 ms deadline forced the first job to time out. Recovery is
        # about slot release, independent of thread scheduling on a busy host.
        handler._deadline = 5
        self.assertEqual(handler(load_event("check-photo"))["statusCode"], 200)
        self.assertEqual(self.leftovers(), [])

    def test_lambda_context_remaining_time(self):
        class Context:
            def __init__(self, ms):
                self.ms = ms

            def get_remaining_time_in_millis(self):
                return self.ms

        self.assertEqual(self.handler(load_event("analyze-quick"), Context(1000))["statusCode"], 503)
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(self.handler(load_event("analyze-quick"), Context(29000))["statusCode"], 200)

    def test_invalid_deadline_environment_falls_back(self):
        from unittest.mock import patch
        handler = Adapter(self.fake.operations, tempdir=self.tmp.name)
        for value in ("nan", "-1", "soon"):
            with patch.dict("os.environ", VIRASAT_SAM_DEADLINE=value):
                self.assertEqual(handler._budget(None), 25.0)


class Check(Base):
    def test_happy_path_with_fake(self):
        result = self.handler(load_event("check-photo"))
        self.assertEqual(result["statusCode"], 200)
        kind, step, jpeg = self.fake.calls[0]
        self.assertTrue(jpeg.startswith(b"\xff\xd8\xff") and jpeg.endswith(b"\xff\xd9"))
        self.assertEqual(step["id"], "s2")

    def test_outer_and_inner_base64_are_distinct(self):
        event = load_event("check-photo")
        inner = json.loads(event["body"])["jpeg"]
        event.update(body=b64(event["body"].encode()), isBase64Encoded=True)
        self.assertEqual(self.handler(event)["statusCode"], 200)
        self.assertEqual(b64(self.fake.calls[-1][2]), inner)
        # The outer layer must not be decoded twice and the inner layer must still be decoded.
        double = load_event("check-photo")
        payload = json.loads(double["body"])
        payload["jpeg"] = b64(payload["jpeg"].encode())
        double["body"] = json.dumps(payload)
        self.assertEqual(self.handler(double)["statusCode"], 422)

    def test_invalid_inputs(self):
        cases = {
            "missing jpeg": {"step": {"cue": "ok"}},
            "missing step": {"jpeg": b64(b"\xff\xd8\xff\xff\xd9")},
            "bad inner base64": {"step": {"cue": "ok"}, "jpeg": "%%%"},
            "png": {"step": {"cue": "ok"}, "jpeg": b64(b"\x89PNG\r\n\x1a\n")},
            "blank cue": {"step": {"cue": "  "}, "jpeg": b64(b"\xff\xd8\xff\xff\xd9")},
            "list body": [1],
            "number cue": {"step": {"cue": 3}, "jpeg": b64(b"\xff\xd8\xff\xff\xd9")},
        }
        for name, payload in cases.items():
            event = load_event("check-photo")
            event["body"] = json.dumps(payload)
            self.assertEqual(self.handler(event)["statusCode"], 422, name)
        deep = load_event("check-photo")
        deep["body"] = "[" * 100000 + "]" * 100000
        self.assertEqual(self.handler(deep)["statusCode"], 422)
        deep["body"] = "[" * 200000
        self.assertEqual(self.handler(deep)["statusCode"], 422)
        bad_utf8 = load_event("check-photo")
        bad_utf8.update(body=b64(b"\xff\xfe{"), isBase64Encoded=True)
        self.assertEqual(self.handler(bad_utf8)["statusCode"], 422)
        self.assertEqual(self.fake.calls, [])

    def test_check_requires_json_and_limit(self):
        from virasat_sam import adapter
        event = load_event("check-photo")
        event["headers"]["Content-Type"] = "text/json"
        self.assertEqual(self.handler(event)["statusCode"], 415)
        event = load_event("check-photo")
        event["body"] = " " * (adapter.MAX_DECODED["/api/check"] + 1)
        self.assertEqual(self.handler(event)["statusCode"], 413)


if __name__ == "__main__":
    unittest.main()
