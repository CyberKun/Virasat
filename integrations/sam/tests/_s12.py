"""Sprint 12 test helpers.

FakeRequest is a MOCKED TRANSPORT: it stands in for http.server's request
handler without a socket. SyntheticOps is a SYNTHETIC HANDLER: its results are
fabricated fixtures, never model output. in_process_planner() runs the REAL
SAM planner code (src/virasat_sam/planner.py) in this process, without SAM CLI,
a container or HTTP. Only test_s12_live.py talks to a real SAM local API.
"""
import base64
import http.client
import io
import json
import threading
import time

import _support  # noqa: F401  (puts integrations/sam and src on sys.path)
import s12_jobs
from virasat_sam import planner as sam_planner

SYNTHETIC_JPEG = b"\xff\xd8\xff\xe0synthetic-jpeg\xff\xd9"
SYNTHETIC_RECIPE = {"title": "SYNTHETIC job fixture", "sample": False,
                    "steps": [{"id": "s1", "instruction": "Synthetic step", "cue": "Synthetic cue",
                               "evidence": [{"source": "speech", "at": 1, "text": "synthetic"}]}]}
SYNTHETIC_CHECK = {"decision": "uncertain", "reason": "SYNTHETIC fixture", "action": "SYNTHETIC fixture"}


class Conn:
    def __init__(self):
        self.timeouts = []

    def settimeout(self, value):
        self.timeouts.append(value)


class FakeRequest:
    """MOCKED TRANSPORT for LocalJobs.handle. Records what would have been sent."""

    def __init__(self, method, path, headers=None, body=b"", *, client="127.0.0.1",
                 host="127.0.0.1:8765", rfile=None, x_virasat=True):
        base = {"Host": host}
        if x_virasat:
            base["X-Virasat"] = "1"
        if body and method == "POST":
            base["Content-Length"] = str(len(body))
        base.update(headers or {})
        raw = "".join(f"{k}: {v}\r\n" for k, v in base.items() if v is not None) + "\r\n"
        self.headers = http.client.parse_headers(io.BytesIO(raw.encode("latin-1")))
        self.command, self.path = method, path
        self.client_address = (client, 50000)
        self.rfile = rfile if rfile is not None else io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.connection = Conn()
        self.status = None
        self.sent = {}

    def send_response(self, status):
        self.status = status

    def send_header(self, name, value):
        self.sent[name] = value

    def end_headers(self):
        pass

    def json(self):
        return json.loads(self.wfile.getvalue())


class SyntheticOps:
    """SYNTHETIC HANDLER. Counts calls; can block until released or raise."""

    def __init__(self, result=None, check_result=None, raises=None, block=False):
        self.calls = []
        self.started = threading.Event()
        self.release = threading.Event()
        self.files_seen = []
        self._result = SYNTHETIC_RECIPE if result is None else result
        self._check = SYNTHETIC_CHECK if check_result is None else check_result
        self._raises = raises
        if not block:
            self.release.set()

    def _wait(self):
        self.started.set()
        assert self.release.wait(10), "synthetic operation was never released"
        if self._raises is not None:
            raise self._raises

    def analyze(self, path, workdir, *, mode, hindi):
        self.calls.append(("analyze", mode, hindi, path.read_bytes()))
        self.files_seen.append((path, workdir))
        self._wait()
        return self._result

    def check(self, step, jpeg):
        self.calls.append(("check", step, jpeg))
        self._wait()
        return self._check

    @staticmethod
    def words(value):
        return isinstance(value, str) and 0 < len(value.strip()) <= 2000

    def operations(self, no_directions=()):
        return s12_jobs.HostOperations(analyze=self.analyze, check=self.check, words=self.words,
                                       no_directions=no_directions)


class Ctx:
    aws_request_id = "in-process-test"


def plan_event(body: bytes, headers=None):
    return {"version": "2.0", "rawPath": sam_planner.ROUTE, "rawQueryString": "",
            "requestContext": {"http": {"method": "POST"}},
            "headers": headers or {"content-type": "application/json", "x-virasat": "1"},
            "body": body.decode("ascii"), "isBase64Encoded": False}


class InProcessPlanner:
    """Transport that runs the REAL planner handler in-process (no SAM CLI or HTTP).
    Records request bodies; can block, fail or rewrite the response."""

    def __init__(self, rewrite=None, fail=None, block=False):
        self.bodies = []
        self.rewrite = rewrite
        self.fail = fail
        self.started = threading.Event()
        self.release = threading.Event()
        if not block:
            self.release.set()

    def __call__(self, body, timeout):
        self.bodies.append(body)
        self.started.set()
        assert self.release.wait(10)
        if self.fail is not None:
            raise self.fail
        out = sam_planner.handle(plan_event(body), Ctx())
        status, ctype, data = out["statusCode"], out["headers"]["Content-Type"], out["body"].encode()
        if self.rewrite:
            status, ctype, data = self.rewrite(status, ctype, data)
        return status, ctype, data


def b64(data):
    return base64.b64encode(data).decode("ascii")


def wait_until(predicate, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()
