"""Sprint 12 opt-in asynchronous local jobs, gated by a SAM local execution plan.

Runs inside the Windows development server (server.py). Standard library only.

    POST   /api/local-jobs/analyze   raw video body, same headers as /api/analyze
    POST   /api/local-jobs/check     JSON {"step", "jpeg"}, same as /api/check
    GET    /api/local-jobs/{id}      X-Virasat-Job-Key: <capability>
    DELETE /api/local-jobs/{id}      X-Virasat-Job-Key: <capability>

When VIRASAT_SAM_JOBS=1, each job sends bounded metadata (no media, names,
capabilities or secrets) to the fixed loopback SAM local API at
http://127.0.0.1:<VIRASAT_SAM_PORT or 3001>/api/local-jobs/plan, verifies the
returned plan and its binding, and only then calls the injected core.analyze or
core.check on the host. Without an accepted plan nothing runs. When the flag is
unset every job route answers 404, exactly like an unmounted route.

Wiring (server.py, done by Codex):

    jobs = s12_jobs.LocalJobs.from_env(slot, s12_jobs.HostOperations.from_core(core, NoDirections))
    # first line of do_GET, do_POST and a new do_DELETE:
    if jobs.handle(self): return

LocalJobs.handle(request: http.server.BaseHTTPRequestHandler) -> bool returns
True when it wrote a response and False for paths outside /api/local-jobs.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import http.client
import json
import logging
import math
import os
import re
import secrets
import shutil
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

LOG = logging.getLogger("virasat.jobs")

PREFIX = "/api/local-jobs/"
PLAN_ROUTE = "/api/local-jobs/plan"
PLAN_HOST = "127.0.0.1"           # fixed; never configurable
DEFAULT_PLAN_PORT = 3001
KEY_HEADER = "X-Virasat-Job-Key"
VERSION = 1

MODES = ("speech", "quick", "detailed", "full")
LANGUAGES = ("auto", "hi")
VIDEO_TYPES = ("video/mp4", "video/webm", "video/quicktime")
MIB = 1024 * 1024
STEPS = {
    "analyze": ["stream-input", "core.analyze", "validate-result", "delete-input"],
    "check": ["validate-jpeg", "core.check", "validate-result", "delete-input"],
}
JOB_ID = re.compile(r"[A-Za-z0-9_-]{22}")
KEY = re.compile(r"[A-Za-z0-9_-]{43}")
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
ACTIVE = ("planning", "running")
MAX_PLAN_RESPONSE = 16 * 1024

ERRORS = {
    "header": (403, "Missing local client header"),
    "origin": (403, "Local jobs accept same-origin loopback requests only"),
    "route": (404, "Unknown route"),
    "job": (404, "Unknown job"),
    "media": (415, "Unsupported media type"),
    "size": (413, "Invalid upload size"),
    "busy": (409, "One recording is already processing"),
    "rate": (429, "Polling too quickly"),
    "upload": (400, "The upload did not complete"),
    "directions": (422, "No clear spoken cooking directions found. Try a narrated clip."),
    "invalid": (422, "Unable to verify the input or result. Try another clip or image."),
    "denied": (422, "The local SAM planner rejected this job."),
    "unavailable": (503, "Processing unavailable. Check the local server and installed models, then try again."),
    "planner": (503, "Local SAM planner unavailable. Start the SAM local API, then try again."),
    "plan": (502, "The local SAM plan could not be verified."),
    "closed": (503, "Local jobs are shutting down"),
    "timeout": (504, "Processing did not finish within the local time limit."),
    "cancelled": (499, "The job was cancelled"),
    "abandoned": (410, "The job was abandoned because nobody was polling it"),
    "result": (500, "The result was too large to return"),
    "failed": (500, "Processing failed"),
}


# Plan binding ---------------------------------------------------------------

def canonical(value: Any) -> bytes:
    """Canonical JSON shared byte-for-byte with src/virasat_sam/planner.py."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def binding(request: dict) -> str:
    return hashlib.sha256(b"virasat-s12-plan\n" + canonical(request)).hexdigest()


class PlanError(Exception):
    """key is one of planner (unavailable), denied, plan (malformed, mismatch, stale, replay)."""

    def __init__(self, key: str, detail: str):
        super().__init__(detail)
        self.key = key
        self.detail = detail


def _strict(name):
    raise ValueError(name)


Transport = Callable[[bytes, float], "tuple[int, str, bytes]"]


class SamPlanner:
    """Requests and verifies plans from the loopback SAM local API.

    transport(body, timeout) -> (status, content_type, body) may be injected for
    offline tests. The default uses http.client directly against 127.0.0.1, so no
    proxy, redirect or name resolution is involved.
    """

    def __init__(self, port: int = DEFAULT_PLAN_PORT, timeout: float = 90.0,
                 transport: Transport | None = None, wall: Callable[[], float] = time.time):
        if not (isinstance(port, int) and 1024 <= port <= 65535):
            raise ValueError("port")
        self.port = port
        self.timeout = float(min(max(timeout, 1.0), 240.0))
        self._transport = transport or self._http
        self._wall = wall
        self._lock = threading.Lock()
        self._consumed: dict[str, int] = {}

    @classmethod
    def from_env(cls) -> "SamPlanner":
        port = DEFAULT_PLAN_PORT
        raw = os.environ.get("VIRASAT_SAM_PORT", "")
        if raw.isdecimal() and 1024 <= int(raw) <= 65535:
            port = int(raw)
        timeout = 90.0
        try:
            timeout = float(os.environ.get("VIRASAT_SAM_PLAN_TIMEOUT", "90"))
        except ValueError:
            pass
        if not math.isfinite(timeout):
            timeout = 90.0
        return cls(port=port, timeout=timeout)

    def _http(self, body: bytes, timeout: float):
        conn = http.client.HTTPConnection(PLAN_HOST, self.port, timeout=timeout)
        try:
            conn.request("POST", PLAN_ROUTE, body=body, headers={
                "Content-Type": "application/json", "X-Virasat": "1", "Accept": "application/json"})
            resp = conn.getresponse()
            data = resp.read(MAX_PLAN_RESPONSE + 1)
            return resp.status, resp.getheader("Content-Type", ""), data
        finally:
            conn.close()

    def window(self) -> int:
        return int(min(300, max(10, math.ceil(self.timeout) + 30)))

    def metadata(self, job_id: str, operation: str, mode, language, size: int, seconds) -> dict:
        issued = int(self._wall())
        return {"version": VERSION, "jobId": job_id, "operation": operation, "mode": mode,
                "language": language, "size": size, "seconds": seconds,
                "nonce": secrets.token_urlsafe(32), "issuedAt": issued, "expiresAt": issued + self.window()}

    def obtain(self, request: dict) -> dict:
        """Fetch and verify one plan. Raises PlanError. Never retries."""
        try:
            status, ctype, data = self._transport(canonical(request), self.timeout)
        except (OSError, http.client.HTTPException) as exc:
            raise PlanError("planner", type(exc).__name__) from None
        return self.verify(request, status, ctype, data)

    def verify(self, request: dict, status: int, ctype: str, data: bytes) -> dict:
        if not isinstance(data, (bytes, bytearray)) or len(data) > MAX_PLAN_RESPONSE:
            raise PlanError("plan", "size")
        if (ctype or "").split(";", 1)[0].strip().lower() != "application/json":
            raise PlanError("planner" if status != 200 else "plan", "content-type")
        try:
            doc = json.loads(bytes(data), parse_constant=_strict)
        except (ValueError, RecursionError, UnicodeDecodeError):
            raise PlanError("plan", "json") from None
        if status != 200:
            if 400 <= status < 500 and isinstance(doc, dict) and doc.get("decision") == "deny":
                raise PlanError("denied", "deny")
            raise PlanError("planner", f"status {status}")
        if not isinstance(doc, dict) or set(doc) != {"version", "decision", "binding", "plan", "issuer"}:
            raise PlanError("plan", "fields")
        if doc["version"] != VERSION or type(doc["version"]) is not int or doc["decision"] != "allow":
            raise PlanError("plan", "decision")
        if not isinstance(doc["binding"], str) or not hmac.compare_digest(doc["binding"], binding(request)):
            raise PlanError("plan", "binding")
        plan = doc["plan"]
        keys = {"jobId", "operation", "mode", "language", "size", "seconds", "nonce", "expiresAt",
                "steps", "limits"}
        if not isinstance(plan, dict) or set(plan) != keys:
            raise PlanError("plan", "plan-fields")
        for name in ("jobId", "operation", "mode", "language", "size", "seconds", "nonce", "expiresAt"):
            if canonical(plan[name]) != canonical(request[name]):
                raise PlanError("plan", f"mismatch {name}")
        if plan["steps"] != STEPS.get(request["operation"]):
            raise PlanError("plan", "steps")
        limits = plan["limits"]
        if not (isinstance(limits, dict) and set(limits) == {"maxSeconds", "maxResultBytes"}
                and all(type(v) is int for v in limits.values())
                and 1 <= limits["maxSeconds"] <= 3600 and 1 <= limits["maxResultBytes"] <= 8 * MIB):
            raise PlanError("plan", "limits")
        issuer = doc["issuer"]
        if not (isinstance(issuer, dict) and set(issuer) == {"kind", "function", "requestId"}
                and issuer["kind"] == "sam-local"
                and all(v is None or (isinstance(v, str) and len(v) <= 64)
                        for v in (issuer["function"], issuer["requestId"]))):
            raise PlanError("plan", "issuer")
        now = self._wall()
        with self._lock:
            for nonce, expiry in list(self._consumed.items()):
                if expiry < now - 60:
                    del self._consumed[nonce]
            if now > request["expiresAt"]:
                raise PlanError("plan", "stale")
            if request["nonce"] in self._consumed:
                raise PlanError("plan", "replay")
            self._consumed[request["nonce"]] = request["expiresAt"]
        return {"limits": dict(limits), "issuer": dict(issuer), "binding": doc["binding"]}


# Host operations ------------------------------------------------------------

@dataclass(frozen=True)
class HostOperations:
    """analyze(path, workdir, mode=, hindi=) -> recipe; check(step, jpeg) -> result;
    words(value) -> bool; no_directions: exception types meaning 'no spoken directions'."""
    analyze: Callable[..., dict]
    check: Callable[[dict, bytes], dict]
    words: Callable[[Any], bool]
    no_directions: tuple = ()

    @classmethod
    def from_core(cls, core, no_directions=()) -> "HostOperations":
        types = no_directions if isinstance(no_directions, tuple) else (no_directions,)
        return cls(analyze=core.analyze, check=core.check, words=core.words, no_directions=types)


@dataclass(frozen=True)
class Limits:
    max_video: int = 200 * MIB
    max_check: int = 8 * MIB
    max_records: int = 8
    retention: float = 600.0
    abandon_after: float = 90.0
    min_poll: float = 0.25
    max_polls: int = 4000
    time_limit: dict = field(default_factory=lambda: {"analyze": 900.0, "check": 240.0})
    max_result: dict = field(default_factory=lambda: {"analyze": 1 * MIB, "check": 16 * 1024})
    read_timeout: float = 60.0


class _Reject(Exception):
    def __init__(self, key: str):
        super().__init__(key)
        self.key = key


class _Job:
    __slots__ = ("id", "key_hash", "operation", "mode", "language", "size", "seconds", "folder",
                 "video", "step", "image", "state", "error", "result", "created", "last_seen",
                 "last_poll", "polls", "deadline", "finished", "worker", "active", "issuer",
                 "dispatched")

    def __init__(self, job_id, key_hash, operation, now):
        self.id, self.key_hash, self.operation = job_id, key_hash, operation
        self.mode = self.language = self.seconds = None
        self.size = 0
        self.folder: Path | None = None
        self.video: Path | None = None
        self.step = self.image = None
        self.state = "planning"
        self.error: str | None = None
        self.result = None
        self.created = self.last_seen = now
        self.last_poll = 0.0
        self.polls = 0
        self.deadline = math.inf
        self.finished: float | None = None
        self.worker: threading.Thread | None = None
        self.active = True
        self.issuer = None
        self.dispatched = False


def _key_hash(key: str) -> bytes:
    return hashlib.sha256(key.encode("ascii")).digest()


def _host_port(value: str):
    parts = urlsplit("http://" + value)
    try:
        port = parts.port
    except ValueError:
        return None
    if parts.username is not None or parts.password is not None or parts.path or parts.query:
        return None
    return parts.hostname, port


class LocalJobs:
    """Thread-safe job manager. One instance per server process."""

    def __init__(self, slot, operations: HostOperations, planner: SamPlanner | None, *,
                 enabled: bool = True, tempdir: str | None = None, limits: Limits = Limits(),
                 clock: Callable[[], float] = time.monotonic):
        self._slot = slot
        self._ops = operations
        self._planner = planner
        self.enabled = bool(enabled) and planner is not None
        self._tempdir = tempdir
        self.limits = limits
        self._clock = clock
        self._lock = threading.Lock()
        self._jobs: dict[str, _Job] = {}
        self._closed = False

    @classmethod
    def from_env(cls, slot, operations: HostOperations) -> "LocalJobs":
        enabled = os.environ.get("VIRASAT_SAM_JOBS") == "1"
        return cls(slot, operations, SamPlanner.from_env() if enabled else None, enabled=enabled)

    # HTTP entry -----------------------------------------------------------
    def handle(self, request) -> bool:
        path = request.path
        if not (path == PREFIX.rstrip("/") or path.startswith(PREFIX)):
            return False
        try:
            self._dispatch(request)
        except _Reject as exc:
            self._send(request, *ERRORS[exc.key], extra={"Retry-After": "1"} if exc.key == "rate" else None)
        except Exception as exc:  # never leak details
            LOG.error("Local job route error: %s", type(exc).__name__)
            self._send(request, *ERRORS["failed"])
        return True

    def _dispatch(self, request):
        if not self.enabled:
            raise _Reject("route")
        method, path = request.command, request.path
        if "?" in path or "#" in path:
            raise _Reject("route")
        if request.headers.get("X-Virasat") != "1":
            raise _Reject("header")
        if not self._same_origin(request):
            raise _Reject("origin")
        self.sweep()
        if method == "POST" and path == PREFIX + "analyze":
            return self._submit_analyze(request)
        if method == "POST" and path == PREFIX + "check":
            return self._submit_check(request)
        job_id = path[len(PREFIX):]
        if method in ("GET", "DELETE") and JOB_ID.fullmatch(job_id):
            job = self._authorise(job_id, request.headers.get(KEY_HEADER))
            return self._status(request, job) if method == "GET" else self._cancel(request, job)
        raise _Reject("route")

    @staticmethod
    def _same_origin(request) -> bool:
        client = (request.client_address or ("",))[0]
        if not (client.startswith("127.") or client == "::1" or client == "::ffff:127.0.0.1"):
            return False
        host = request.headers.get("Host")
        parsed = _host_port(host) if host else None
        if not parsed or parsed[0] not in LOOPBACK_HOSTS:
            return False
        origin = request.headers.get("Origin")
        if origin is not None and origin != "http://" + host:
            return False
        site = request.headers.get("Sec-Fetch-Site")
        if site is not None and site != "same-origin":
            return False
        return True

    def _send(self, request, status: int, message, *, payload=None, extra=None):
        body = payload if payload is not None else {"error": message}
        data = json.dumps(body, allow_nan=False).encode()
        request.send_response(status)
        request.send_header("Content-Type", "application/json")
        request.send_header("Content-Length", str(len(data)))
        request.send_header("Cache-Control", "no-store")
        request.send_header("X-Content-Type-Options", "nosniff")
        for name, value in (extra or {}).items():
            request.send_header(name, value)
        request.end_headers()
        request.wfile.write(data)

    # Submission ------------------------------------------------------------
    def _content_length(self, request, limit: int) -> int:
        size = request.headers.get("Content-Length", "")
        if not size.isdecimal() or len(size) > 10 or not 0 < int(size) <= limit:
            raise _Reject("size")
        return int(size)

    def _reserve(self):
        """Acquire the shared slot or raise busy/closed. The caller owns the slot."""
        with self._lock:
            if self._closed:
                raise _Reject("closed")
            if len(self._jobs) >= self.limits.max_records and not self._evict_one():
                raise _Reject("busy")
        if not self._slot.acquire(False):
            raise _Reject("busy")

    def _evict_one(self) -> bool:
        done = [j for j in self._jobs.values() if not j.active]
        if not done:
            return False
        oldest = min(done, key=lambda j: j.finished or 0)
        del self._jobs[oldest.id]
        return True

    def _submit_analyze(self, request):
        headers = request.headers
        if headers.get_content_type() not in VIDEO_TYPES:
            raise _Reject("media")
        size = self._content_length(request, self.limits.max_video)
        mode = headers.get("X-Virasat-Mode", "quick")
        language = headers.get("X-Virasat-Language", "auto")
        if mode not in MODES or language not in LANGUAGES:
            raise _Reject("invalid")
        seconds = None
        declared = headers.get("X-Virasat-Duration")
        if declared is not None:
            try:
                value = float(declared)
            except ValueError:
                raise _Reject("invalid") from None
            if not (math.isfinite(value) and 0 < value <= 300) or len(declared) > 16:
                raise _Reject("invalid")
            seconds = max(1, min(300, math.ceil(value)))
        self._reserve()
        folder = None
        try:
            folder = Path(tempfile.mkdtemp(prefix="virasat-job-", dir=self._tempdir))
            video = folder / "input.video"
            try:
                request.connection.settimeout(self.limits.read_timeout)
            except (AttributeError, OSError):
                pass
            left = size
            try:
                with video.open("xb") as out:
                    while left:
                        chunk = request.rfile.read(min(left, MIB))
                        if not chunk:
                            raise _Reject("upload")
                        out.write(chunk)
                        left -= len(chunk)
            except OSError:
                raise _Reject("upload") from None
            job, key = self._new_job("analyze")
            job.mode, job.language, job.size, job.seconds = mode, language, size, seconds
            job.folder, job.video = folder, video
        except BaseException:
            self._remove(folder)
            self._slot.release()
            raise
        self._start(request, job, key)

    def _submit_check(self, request):
        if request.headers.get_content_type() != "application/json":
            raise _Reject("media")
        size = self._content_length(request, self.limits.max_check)
        self._reserve()
        try:
            try:
                request.connection.settimeout(self.limits.read_timeout)
            except (AttributeError, OSError):
                pass
            try:
                data = request.rfile.read(size)
            except OSError:
                raise _Reject("upload") from None
            if len(data) != size:
                raise _Reject("upload")
            try:
                body = json.loads(data)
                image = base64.b64decode(body["jpeg"], validate=True)
                step = body["step"]
                ok = (image.startswith(b"\xff\xd8\xff") and image.endswith(b"\xff\xd9")
                      and isinstance(step, dict) and self._ops.words(step["cue"]))
            except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
                raise _Reject("invalid") from None
            if not ok:
                raise _Reject("invalid")
            job, key = self._new_job("check")
            job.step, job.image, job.size = step, image, len(image)
        except BaseException:
            self._slot.release()
            raise
        self._start(request, job, key)

    def _new_job(self, operation: str) -> tuple[_Job, str]:
        key = secrets.token_urlsafe(32)
        return _Job(secrets.token_urlsafe(16), _key_hash(key), operation, self._clock()), key

    def _start(self, request, job: _Job, key: str):
        worker = threading.Thread(target=self._work, args=(job,), name="virasat-local-job", daemon=True)
        job.worker = worker
        with self._lock:
            self._jobs[job.id] = job
        try:
            worker.start()
        except BaseException:
            with self._lock:
                self._jobs.pop(job.id, None)
            self._remove(job.folder)
            self._slot.release()
            raise
        LOG.info("Local job %s accepted (%s)", job.id[:6], job.operation)
        self._send(request, 202, None, payload={"id": job.id, "key": key, "status": "planning"})

    # Worker ----------------------------------------------------------------
    def _work(self, job: _Job):
        outcome: tuple[str, Any] | None = None
        try:
            outcome = self._execute(job)
        except BaseException as exc:  # recorded, never re-raised
            outcome = ("failed", self._error_key(exc))
        finally:
            try:
                self._remove(job.folder)
                job.image = job.step = None
                with self._lock:
                    job.active = False
                    job.finished = self._clock()
                    if job.state in ACTIVE:
                        state, value = outcome or ("failed", "failed")
                        if job.finished > job.deadline:
                            job.state, job.error = "timeout", "timeout"
                        elif self._abandoned(job):
                            job.state, job.error = "cancelled", "abandoned"
                        elif state == "done":
                            job.state, job.result = "done", value
                        else:
                            job.state, job.error = "failed", value
                        if state == "done" and job.state != "done":
                            LOG.info("Local job %s discarded a late result", job.id[:6])
                    elif outcome and outcome[0] == "done":
                        LOG.info("Local job %s discarded a late result", job.id[:6])
            finally:
                self._slot.release()
            LOG.info("Local job %s stopped: %s", job.id[:6], job.state)

    def _execute(self, job: _Job):
        if self._stopping(job):
            return ("failed", "cancelled")
        request = self._planner.metadata(job.id, job.operation, job.mode, job.language, job.size, job.seconds)
        try:
            plan = self._planner.obtain(request)
        except PlanError as exc:
            LOG.warning("Local job %s plan refused: %s", job.id[:6], exc.key)
            return ("failed", exc.key)
        limits = plan["limits"]
        with self._lock:
            if job.state not in ACTIVE:
                return ("failed", "cancelled")
            job.state = "running"
            job.dispatched = True
            job.issuer = plan["issuer"]
            seconds = min(float(limits["maxSeconds"]), self.limits.time_limit[job.operation])
            job.deadline = self._clock() + seconds
        if job.operation == "analyze":
            result = self._ops.analyze(job.video, job.folder, mode=job.mode, hindi=job.language == "hi")
        else:
            result = self._ops.check(job.step, job.image)
        if not isinstance(result, dict):
            return ("failed", "invalid")
        cap = min(limits["maxResultBytes"], self.limits.max_result[job.operation])
        if len(json.dumps(result, allow_nan=False).encode()) > cap:
            return ("failed", "result")
        return ("done", result)

    def _error_key(self, exc: BaseException) -> str:
        if self._ops.no_directions and isinstance(exc, self._ops.no_directions):
            return "directions"
        if isinstance(exc, (ImportError, RuntimeError)) and not isinstance(exc, RecursionError):
            return "unavailable"
        if isinstance(exc, (KeyError, TypeError, ValueError, OverflowError, RecursionError)):
            return "invalid"
        LOG.error("Local job processing error: %s", type(exc).__name__)
        return "failed"

    def _stopping(self, job: _Job) -> bool:
        with self._lock:
            return job.state not in ACTIVE

    def _abandoned(self, job: _Job) -> bool:
        return self._clock() - job.last_seen > self.limits.abandon_after

    def _remove(self, folder: Path | None):
        if folder is None:
            return
        for attempt in range(5):
            try:
                shutil.rmtree(folder)
                return
            except FileNotFoundError:
                return
            except OSError:
                time.sleep(0.2 * (attempt + 1))
        LOG.error("Local job folder could not be removed")

    # Status, cancel, sweep -------------------------------------------------
    def _authorise(self, job_id: str, key) -> _Job:
        with self._lock:
            job = self._jobs.get(job_id)
        expected = job.key_hash if job else _key_hash("x" * 43)
        given = _key_hash(key) if isinstance(key, str) and KEY.fullmatch(key) else b""
        if not hmac.compare_digest(expected, given) or job is None:
            raise _Reject("job")
        return job

    def _status(self, request, job: _Job):
        now = self._clock()
        with self._lock:
            if job.polls >= self.limits.max_polls:
                raise _Reject("rate")  # no longer counts as a live client
            if now - job.last_poll < self.limits.min_poll:
                job.last_seen = now
                raise _Reject("rate")
            job.polls += 1
            job.last_poll = job.last_seen = now
            payload = self._view(job, now)
        self._send(request, 200, None, payload=payload)

    def _view(self, job: _Job, now: float) -> dict:
        view = {"id": job.id, "status": job.state, "active": job.active,
                "elapsed": int(now - job.created)}
        if job.issuer:
            view["plan"] = dict(job.issuer)
        if job.state == "done":
            view["result"] = job.result
        elif job.state not in ACTIVE:
            code, message = ERRORS[job.error or "failed"]
            view.update(error=message, code=code)
        return view

    def _cancel(self, request, job: _Job):
        with self._lock:
            if job.active:
                if job.state in ACTIVE:
                    job.state, job.error = "cancelled", "cancelled"
                # The worker keeps the slot and its inputs until it actually stops.
                payload, status = {"id": job.id, "status": "cancelling"}, 202
            else:
                self._jobs.pop(job.id, None)
                job.result = None
                payload, status = {"id": job.id, "status": "removed"}, 200
        self._send(request, status, None, payload=payload)

    def sweep(self):
        """Mark timed-out and abandoned jobs, and drop expired terminal records."""
        now = self._clock()
        with self._lock:
            for job in list(self._jobs.values()):
                if job.state in ACTIVE and now > job.deadline:
                    job.state, job.error = "timeout", "timeout"
                elif job.state in ACTIVE and now - job.last_seen > self.limits.abandon_after:
                    job.state, job.error = "cancelled", "abandoned"
                if not job.active and job.finished is not None and now - job.finished > self.limits.retention:
                    job.result = None
                    del self._jobs[job.id]

    def shutdown(self, timeout: float = 5.0) -> int:
        """Refuse new jobs, cancel active ones and wait up to timeout. Returns how
        many workers are still running (they keep the slot until they stop)."""
        with self._lock:
            self._closed = True
            workers = []
            for job in self._jobs.values():
                if job.state in ACTIVE:
                    job.state, job.error = "cancelled", "closed"
                if job.active and job.worker:
                    workers.append(job.worker)
        end = time.monotonic() + max(0.0, timeout)
        for worker in workers:
            worker.join(max(0.0, end - time.monotonic()))
        return sum(w.is_alive() for w in workers)

    def snapshot(self) -> list[dict]:
        """Diagnostic view without results or capabilities (tests and logs)."""
        with self._lock:
            return [{"id": j.id[:6], "state": j.state, "active": j.active, "dispatched": j.dispatched}
                    for j in self._jobs.values()]


# Local probe ------------------------------------------------------------------

def probe(port: int | None = None) -> int:
    """Request and verify two synthetic plans from a running SAM local API."""
    planner = SamPlanner.from_env() if port is None else SamPlanner(port=port)
    for args in (("analyze", "full", "auto", 4096, 30), ("check", None, None, 1024, None)):
        request = planner.metadata(secrets.token_urlsafe(16), *args)
        try:
            plan = planner.obtain(request)
        except PlanError as exc:
            print(f"{args[0]}: plan refused ({exc.key}: {exc.detail})")
            return 1
        print(f"{args[0]}: verified plan from {plan['issuer']['kind']} "
              f"function={plan['issuer']['function']} limits={plan['limits']}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Probe the loopback SAM planner with synthetic metadata.")
    parser.add_argument("--probe", action="store_true", required=True)
    parser.add_argument("--port", type=int)
    sys.exit(probe(parser.parse_args().port))
