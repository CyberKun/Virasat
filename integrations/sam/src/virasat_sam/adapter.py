"""API Gateway HTTP API (payload format 2.0) adapter for the Virasat local API.

The adapter mirrors server.py: routes, the X-Virasat header, permitted modes and
languages, media types, image checks, sanitized errors and no-store responses.
It knows nothing about recipe inference. Operations are injected so tests can
exercise every branch without models, and production code imports core lazily.

Request bodies are never logged or echoed back.
"""
from __future__ import annotations

import base64
import binascii
import json
import logging
import math
import os
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

LOG = logging.getLogger("virasat.sam")

# Same values as core.ANALYSIS_MODES and server.py. A test guards against drift.
MODES = ("speech", "quick", "detailed", "full")
LANGUAGES = ("auto", "hi")
VIDEO_TYPES = ("video/mp4", "video/webm", "video/quicktime")
JSON_TYPE = "application/json"

KIB = 1024
MIB = 1024 * KIB
# Synchronous Lambda invocation carries at most 6 MB of request payload and the
# whole event (headers, context, JSON escaping) counts. Base64 adds a third, so
# the encoded body is capped at 4 MiB, leaving room for the event envelope.
MAX_EVENT_BODY_CHARS = 4 * MIB
# Decoded limits per route. 3 MiB of video encodes to exactly 4 MiB of base64.
MAX_DECODED = {
    "/api/analyze": 3 * MIB,
    "/api/check": 1 * MIB,
    "/api/validate-evidence": 256 * KIB,
}
MAX_HEADERS = 64
MAX_HEADER_CHARS = 16 * KIB
DEFAULT_DEADLINE = 25.0
DEADLINE_MARGIN = 2.0
MIN_START_SECONDS = 3.0

ERRORS = {
    "header": (403, "Missing local client header"),
    "route": (404, "Unknown route"),
    "method": (501, "Unsupported method"),
    "media": (415, "Unsupported media type"),
    "size": (413, "Invalid upload size"),
    "busy": (409, "One recording is already processing"),
    "encoding": (400, "Malformed request encoding"),
    "event": (400, "Unsupported event format"),
    "directions": (422, "No clear spoken cooking directions found. Try a narrated clip."),
    "unavailable": (503, "Processing unavailable. Check the local server and installed models, then try again."),
    "invalid": (422, "Unable to verify the input or result. Try another clip or image."),
    "timeout": (504, "Processing did not finish within the local time limit."),
    "failed": (500, "Processing failed"),
}
STRUCTURAL_NOTE = ("Structural consistency check only. It confirms that cited evidence matches the "
                   "submitted observations. It does not verify that the recipe or observations are true.")


class NoDirections(ValueError):
    """Raised by the analyze operation when no spoken directions were found."""


class _Reject(Exception):
    def __init__(self, key: str):
        super().__init__(key)
        self.key = key


@dataclass(frozen=True)
class Operations:
    """analyze(path, workdir, mode=, hindi=) -> recipe; check(step, jpeg) -> result;
    validate(recipe, observations) -> None or raises ValueError/KeyError/TypeError;
    words(value) -> bool."""
    analyze: Callable[..., dict]
    check: Callable[[dict, bytes], dict]
    validate: Callable[[dict, dict], Any]
    words: Callable[[Any], bool]


def response(status: int, payload: dict) -> dict:
    body = json.dumps(payload, allow_nan=False)
    return {
        "statusCode": status,
        "headers": {"Content-Type": JSON_TYPE, "Cache-Control": "no-store"},
        "body": body,
        "isBase64Encoded": False,
    }


def error(key: str) -> dict:
    status, message = ERRORS[key]
    return response(status, {"error": message})


def _headers(event: dict) -> dict[str, str]:
    raw = event.get("headers") or {}
    if not isinstance(raw, dict) or len(raw) > MAX_HEADERS:
        raise _Reject("event")
    out: dict[str, str] = {}
    total = 0
    for name, value in raw.items():
        if not isinstance(name, str) or not isinstance(value, str):
            raise _Reject("event")
        total += len(name) + len(value)
        out[name.lower()] = value
    if total > MAX_HEADER_CHARS:
        raise _Reject("event")
    return out


def content_type(value: str | None) -> str:
    """Like email.message.get_content_type: lowercase type/subtype, defaulting to text/plain."""
    main = (value or "").split(";", 1)[0].strip().lower()
    return main if main.count("/") == 1 else "text/plain"


def decode_body(event: dict, limit: int) -> bytes:
    """Decode the outer API Gateway body. Size is checked before and after decoding."""
    body = event.get("body")
    if body is None:
        raise _Reject("size")
    if not isinstance(body, str):
        raise _Reject("event")
    if len(body) > MAX_EVENT_BODY_CHARS:
        raise _Reject("size")
    if event.get("isBase64Encoded") is True:
        # Reject before allocating when the encoded length cannot fit the limit.
        if (len(body) // 4) * 3 - 2 > limit:
            raise _Reject("size")
        try:
            data = base64.b64decode(body.encode("ascii"), validate=True)
        except (UnicodeEncodeError, binascii.Error, ValueError):
            raise _Reject("encoding") from None
    elif event.get("isBase64Encoded") in (False, None):
        try:
            data = body.encode("utf-8")
        except UnicodeEncodeError:
            raise _Reject("encoding") from None
    else:
        raise _Reject("event")
    if not 0 < len(data) <= limit:
        raise _Reject("size")
    return data


def _strict_constant(name: str):
    raise ValueError(f"Non-finite JSON constant {name}")


def parse_json(data: bytes, *, strict: bool = False) -> Any:
    try:
        return json.loads(data, parse_constant=_strict_constant if strict else None)
    except RecursionError:
        raise ValueError("JSON nesting too deep") from None


class Adapter:
    """One adapter per execution environment. Lambda sends one event at a time;
    the slot still prevents overlapping work if a timed-out job is unfinished."""

    def __init__(self, operations: Callable[[], Operations], *, deadline: float | None = None,
                 tempdir: str | None = None):
        self._operations = operations
        self._deadline = deadline
        self._tempdir = tempdir
        self._slot = threading.BoundedSemaphore(1)

    # Entry point -----------------------------------------------------------
    def __call__(self, event: Any, context: Any = None) -> dict:
        try:
            return self._route(event, context)
        except _Reject as exc:
            return error(exc.key)
        except Exception as exc:  # never leak details
            LOG.error("Adapter error: %s", type(exc).__name__)
            return error("failed")

    def _route(self, event: Any, context: Any) -> dict:
        if not isinstance(event, dict) or event.get("version") != "2.0":
            raise _Reject("event")
        http = (event.get("requestContext") or {}).get("http") or {}
        method = http.get("method")
        path = event.get("rawPath")
        if not isinstance(method, str) or not isinstance(path, str):
            raise _Reject("event")
        method = method.upper()
        headers = _headers(event)
        if method == "GET":
            # server.py ignores the query string on GET.
            if path == "/api/health":
                return response(200, {"status": "ok"})
            raise _Reject("route")
        if method != "POST":
            raise _Reject("method")
        return self._post(event, context, headers, path)

    # POST ------------------------------------------------------------------
    def _post(self, event: dict, context: Any, headers: dict, path: str) -> dict:
        if headers.get("x-virasat") != "1":
            raise _Reject("header")
        # server.py compares the full request target, so a query string is unknown.
        if path not in MAX_DECODED or event.get("rawQueryString"):
            raise _Reject("route")
        allowed = VIDEO_TYPES if path == "/api/analyze" else (JSON_TYPE,)
        if content_type(headers.get("content-type")) not in allowed:
            raise _Reject("media")
        data = decode_body(event, MAX_DECODED[path])
        if path == "/api/validate-evidence":
            return self._validate(data)
        budget = self._budget(context)
        if budget is None:
            raise _Reject("unavailable")
        if not self._slot.acquire(False):
            raise _Reject("busy")
        return self._run(path, data, headers, budget)

    def _budget(self, context: Any) -> float | None:
        configured = self._deadline
        if configured is None:
            try:
                configured = float(os.environ.get("VIRASAT_SAM_DEADLINE", DEFAULT_DEADLINE))
            except ValueError:
                configured = DEFAULT_DEADLINE
            if not math.isfinite(configured) or configured <= 0:
                configured = DEFAULT_DEADLINE
        remaining = getattr(context, "get_remaining_time_in_millis", None)
        if callable(remaining):
            configured = min(configured, remaining() / 1000 - DEADLINE_MARGIN)
            if configured < MIN_START_SECONDS:
                return None
        return configured

    def _run(self, path: str, data: bytes, headers: dict, budget: float) -> dict:
        """Run one job in a worker that owns its temporary directory and the slot.

        If the deadline passes, the caller gets 504 and the slot stays held until
        the worker finishes and removes its directory.
        """
        outcome: dict[str, Any] = {}

        def work():
            try:
                with tempfile.TemporaryDirectory(prefix="virasat-sam-", dir=self._tempdir) as folder:
                    outcome["result"] = self._process(path, data, headers, Path(folder))
            except BaseException as exc:  # reported, never re-raised in the worker
                outcome["error"] = exc
            finally:
                self._slot.release()

        worker = threading.Thread(target=work, name="virasat-sam-job", daemon=True)
        try:
            worker.start()
        except BaseException:
            self._slot.release()
            raise
        worker.join(budget)
        if worker.is_alive():
            LOG.error("Processing exceeded %.0f s", budget)
            return error("timeout")
        if "error" in outcome:
            return self._failure(outcome["error"])
        return response(200, outcome["result"])

    def _process(self, path: str, data: bytes, headers: dict, root: Path) -> dict:
        ops = self._operations()
        if path == "/api/analyze":
            video = root / "input.video"
            video.write_bytes(data)
            mode = headers.get("x-virasat-mode", "quick")
            if mode not in MODES:
                raise ValueError("mode")
            language = headers.get("x-virasat-language", "auto")
            if language not in LANGUAGES:
                raise ValueError("language")
            return ops.analyze(video, root, mode=mode, hindi=language == "hi")
        body = parse_json(data)
        # The inner jpeg field is standard base64 inside JSON, separate from the
        # outer API Gateway body encoding handled in decode_body.
        image = base64.b64decode(body["jpeg"], validate=True)
        if not (image.startswith(b"\xff\xd8\xff") and image.endswith(b"\xff\xd9")):
            raise ValueError("jpeg")
        if not ops.words(body["step"]["cue"]):
            raise ValueError("cue")
        return ops.check(body["step"], image)

    @staticmethod
    def _failure(exc: BaseException) -> dict:
        if isinstance(exc, NoDirections):
            return error("directions")
        if isinstance(exc, (ImportError, RuntimeError)) and not isinstance(exc, RecursionError):
            return error("unavailable")
        if isinstance(exc, (KeyError, TypeError, ValueError, OverflowError, RecursionError)):
            return error("invalid")
        LOG.error("Processing error: %s", type(exc).__name__)
        return error("failed")

    # Evidence validation ---------------------------------------------------
    def _validate(self, data: bytes) -> dict:
        try:
            body = parse_json(data, strict=True)
        except ValueError:
            return error("invalid")
        if not (isinstance(body, dict) and isinstance(body.get("recipe"), dict)
                and isinstance(body.get("observations"), dict)):
            return error("invalid")
        try:
            ops = self._operations()
        except ImportError:
            return error("unavailable")
        try:
            ops.validate(body["recipe"], body["observations"])
        except (KeyError, TypeError, ValueError, OverflowError, AttributeError, IndexError, RecursionError):
            return response(422, {"status": "inconsistent", "scope": "structural",
                                  "error": "The evidence is not consistent with the observations.",
                                  "note": STRUCTURAL_NOTE})
        return response(200, {"status": "consistent", "scope": "structural", "note": STRUCTURAL_NOTE})
