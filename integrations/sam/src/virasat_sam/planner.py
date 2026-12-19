"""SAM-side execution planner for Sprint 12 local jobs.

POST /api/local-jobs/plan receives only bounded job metadata from the Windows
host: operation, mode, language, declared size and seconds, a job ID, a random
nonce and an issue/expiry window. It never receives media, file names, browser
capabilities, host secrets or credentials, and it never calls back to the host.

It validates every field and answers with a bounded execution plan bound to the
exact request by a SHA-256 digest of its canonical JSON. The host verifies the
plan, rejects stale, replayed or mismatched plans and runs nothing without it.
This is a policy gate, not an authenticated service: any process that controls
the loopback port could answer. See integrations/sam/README.md.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import time
from typing import Any

ROUTE = "/api/local-jobs/plan"
VERSION = 1
MAX_BODY = 4 * 1024
MAX_HEADERS = 64
MAX_HEADER_CHARS = 16 * 1024
CLOCK_SKEW = 60
MIN_WINDOW = 10
MAX_WINDOW = 300

MODES = ("speech", "quick", "detailed", "full")
LANGUAGES = ("auto", "hi")
MAX_SIZE = {"analyze": 200 * 1024 * 1024, "check": 8 * 1024 * 1024}
MAX_SECONDS_MEDIA = 300
# Host execution limits issued by the plan. The host may only tighten them.
TIME_LIMIT = {"speech": 420, "quick": 600, "detailed": 600, "full": 900, "check": 240}
MAX_RESULT_BYTES = {"analyze": 1024 * 1024, "check": 16 * 1024}
STEPS = {
    "analyze": ["stream-input", "core.analyze", "validate-result", "delete-input"],
    "check": ["validate-jpeg", "core.check", "validate-result", "delete-input"],
}

JOB_ID = re.compile(r"[A-Za-z0-9_-]{22}")
NONCE = re.compile(r"[A-Za-z0-9_-]{43}")
KEYS = {"version", "jobId", "operation", "mode", "language", "size", "seconds",
        "nonce", "issuedAt", "expiresAt"}


def canonical(value: Any) -> bytes:
    """Canonical JSON shared byte-for-byte with integrations/sam/s12_jobs.py."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def binding(request: dict) -> str:
    return hashlib.sha256(b"virasat-s12-plan\n" + canonical(request)).hexdigest()


class Deny(Exception):
    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status = status
        self.reason = reason


def _reply(status: int, payload: dict) -> dict:
    return {"statusCode": status,
            "headers": {"Content-Type": "application/json", "Cache-Control": "no-store"},
            "body": json.dumps(payload, allow_nan=False), "isBase64Encoded": False}


def _deny(status: int, reason: str) -> dict:
    # The reason is a fixed label chosen here, never request content.
    return _reply(status, {"version": VERSION, "decision": "deny", "error": reason})


def _int(value: Any) -> bool:
    return type(value) is int


def _strict(name):
    raise ValueError(name)


def _body(event: dict) -> bytes:
    raw = event.get("body")
    if not isinstance(raw, str) or not raw:
        raise Deny(413, "size")
    if len(raw) > MAX_BODY * 2:
        raise Deny(413, "size")
    if event.get("isBase64Encoded") is True:
        try:
            data = base64.b64decode(raw.encode("ascii"), validate=True)
        except (UnicodeEncodeError, binascii.Error, ValueError):
            raise Deny(400, "encoding") from None
    elif event.get("isBase64Encoded") in (False, None):
        data = raw.encode("utf-8", "strict") if raw.isascii() else b""
        if not data:
            raise Deny(400, "encoding")
    else:
        raise Deny(400, "event")
    if not 0 < len(data) <= MAX_BODY:
        raise Deny(413, "size")
    return data


def _headers(event: dict) -> dict:
    raw = event.get("headers") or {}
    if not isinstance(raw, dict) or len(raw) > MAX_HEADERS:
        raise Deny(400, "event")
    total = sum(len(str(k)) + len(str(v)) for k, v in raw.items())
    if total > MAX_HEADER_CHARS or not all(isinstance(k, str) and isinstance(v, str) for k, v in raw.items()):
        raise Deny(400, "event")
    return {k.lower(): v for k, v in raw.items()}


def check_request(req: Any, now: float) -> dict:
    """Validate job metadata. Returns the request unchanged or raises Deny."""
    if not isinstance(req, dict) or set(req) != KEYS:
        raise Deny(422, "fields")
    if req["version"] != VERSION or not _int(req["version"]):
        raise Deny(422, "version")
    if not isinstance(req["jobId"], str) or not JOB_ID.fullmatch(req["jobId"]):
        raise Deny(422, "job-id")
    if not isinstance(req["nonce"], str) or not NONCE.fullmatch(req["nonce"]):
        raise Deny(422, "nonce")
    op = req["operation"]
    if op not in MAX_SIZE:
        raise Deny(422, "operation")
    if op == "analyze":
        if req["mode"] not in MODES:
            raise Deny(422, "mode")
        if req["language"] not in LANGUAGES:
            raise Deny(422, "language")
        seconds = req["seconds"]
        if seconds is not None and not (_int(seconds) and 0 < seconds <= MAX_SECONDS_MEDIA):
            raise Deny(422, "seconds")
    elif req["mode"] is not None or req["language"] is not None or req["seconds"] is not None:
        raise Deny(422, "check-fields")
    if not (_int(req["size"]) and 0 < req["size"] <= MAX_SIZE[op]):
        raise Deny(422, "size")
    issued, expires = req["issuedAt"], req["expiresAt"]
    if not (_int(issued) and _int(expires) and MIN_WINDOW <= expires - issued <= MAX_WINDOW):
        raise Deny(422, "window")
    if not issued - CLOCK_SKEW <= now <= expires:
        raise Deny(422, "expired")
    return req


def make_plan(req: dict, context: Any = None) -> dict:
    op = req["operation"]
    limit = TIME_LIMIT[req["mode"] if op == "analyze" else "check"]
    request_id = getattr(context, "aws_request_id", None)
    return {
        "version": VERSION,
        "decision": "allow",
        "binding": binding(req),
        "plan": {
            "jobId": req["jobId"], "operation": op, "mode": req["mode"], "language": req["language"],
            "size": req["size"], "seconds": req["seconds"], "nonce": req["nonce"],
            "expiresAt": req["expiresAt"], "steps": list(STEPS[op]),
            "limits": {"maxSeconds": limit, "maxResultBytes": MAX_RESULT_BYTES[op]},
        },
        "issuer": {
            "kind": "sam-local",
            "function": os.environ.get("AWS_LAMBDA_FUNCTION_NAME") or None,
            "requestId": request_id if isinstance(request_id, str) and len(request_id) <= 64 else None,
        },
    }


def handle(event: Any, context: Any = None, *, now: float | None = None) -> dict:
    """API Gateway HTTP API (payload 2.0) handler for POST /api/local-jobs/plan."""
    try:
        if not isinstance(event, dict) or event.get("version") != "2.0":
            raise Deny(400, "event")
        http = (event.get("requestContext") or {}).get("http") or {}
        if http.get("method") != "POST":
            raise Deny(501, "method")
        if event.get("rawPath") != ROUTE or event.get("rawQueryString"):
            raise Deny(404, "route")
        headers = _headers(event)
        if headers.get("x-virasat") != "1":
            raise Deny(403, "header")
        if (headers.get("content-type") or "").split(";", 1)[0].strip().lower() != "application/json":
            raise Deny(415, "media")
        try:
            req = json.loads(_body(event), parse_constant=_strict)
        except (ValueError, RecursionError, UnicodeDecodeError):
            raise Deny(422, "json") from None
        req = check_request(req, time.time() if now is None else now)
        return _reply(200, make_plan(req, context))
    except Deny as exc:
        return _deny(exc.status, exc.reason)
    except Exception:  # never leak details
        return _deny(500, "failed")
