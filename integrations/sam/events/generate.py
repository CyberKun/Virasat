"""Regenerate the synthetic API Gateway HTTP API (payload 2.0) events.

    python integrations/sam/events/generate.py

All content is synthetic. No real recipe, video, photo or transcript is used.
expected.json records the outcome for the staged package (no models) and for
the direct handler tests that inject fakes. Oversize events are built in the
tests because a 4 MiB file adds nothing to the repository.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TINY_JPEG = b"\xff\xd8\xff\xe0synthetic-jpeg\xff\xd9"

OBSERVATIONS = {
    "duration": 20,
    "segments": [
        {"start": 1, "end": 4, "text": "Pour the water into the synthetic pan."},
        {"start": 9, "end": 12, "text": "Wait until it starts to simmer."},
    ],
    "frames": [{"at": 10, "path": "frame-10.jpg"}],
}
RECIPE = {
    "title": "Synthetic simmer test",
    "sample": False,
    "steps": [
        {"id": "s1", "instruction": "Pour water into the pan.", "cue": "Water covers the base.",
         "evidence": [{"source": "speech", "at": 2, "text": "Pour the water into the synthetic pan."}]},
        {"id": "s2", "instruction": "Wait for a simmer.", "cue": "Small bubbles rise at the edge.",
         "evidence": [{"source": "speech", "at": 10, "text": "Wait until it starts to simmer."},
                      {"source": "visual", "at": 10, "text": "Small bubbles at the edge of the pan."}]},
    ],
}
# Counterexample: the quote is not in the transcript and the visual time has no frame.
INVALID = json.loads(json.dumps(RECIPE))
INVALID["steps"][1]["evidence"][0]["text"] = "Add two cups of sugar."
INVALID["steps"][1]["evidence"][1]["at"] = 11


def event(method, path, *, headers=None, body=None, b64=False, query=""):
    return {
        "version": "2.0",
        "routeKey": f"{method} {path}",
        "rawPath": path,
        "rawQueryString": query,
        "headers": headers or {},
        "requestContext": {
            "accountId": "000000000000",
            "apiId": "local",
            "domainName": "127.0.0.1",
            "http": {"method": method, "path": path, "protocol": "HTTP/1.1",
                     "sourceIp": "127.0.0.1", "userAgent": "virasat-synthetic"},
            "requestId": "synthetic",
            "routeKey": f"{method} {path}",
            "stage": "$default",
        },
        "body": body,
        "isBase64Encoded": b64,
    }


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def post(path, payload: bytes, mime, *, local=True, extra=None, encode=True):
    headers = {"Content-Type": mime}
    if local:
        headers["X-Virasat"] = "1"
    headers.update(extra or {})
    body = b64(payload) if encode else payload.decode("utf-8")
    return event("POST", path, headers=headers, body=body, b64=encode)


def check_body(jpeg: str, cue="Small bubbles rise at the edge."):
    return json.dumps({"step": {"id": "s2", "instruction": "Wait for a simmer.", "cue": cue,
                                "evidence": []}, "jpeg": jpeg}).encode()


VIDEO = b"synthetic bytes, not a decodable video"
CASES = {
    "health": (event("GET", "/api/health"), 200, 200),
    "unknown-route": (event("GET", "/api/demo"), 404, 404),
    "analyze-missing-header": (post("/api/analyze", VIDEO, "video/mp4", local=False), 403, 403),
    "analyze-unsupported-media": (post("/api/analyze", VIDEO, "text/plain"), 415, 415),
    "analyze-invalid-mode": (post("/api/analyze", VIDEO, "video/mp4",
                                  extra={"X-Virasat-Mode": "cloud"}), 422, 422),
    "analyze-invalid-language": (post("/api/analyze", VIDEO, "video/webm",
                                      extra={"X-Virasat-Language": "en"}), 422, 422),
    "analyze-malformed-base64": (dict(post("/api/analyze", VIDEO, "video/mp4"), body="@@not-base64@@"),
                                 400, 400),
    "analyze-quick": (post("/api/analyze", VIDEO, "video/mp4",
                           extra={"X-Virasat-Mode": "quick", "X-Virasat-Language": "hi"}), 503, 200),
    "check-malformed-json": (post("/api/check", b"{not json", "application/json"), 422, 422),
    "check-inner-jpeg-invalid": (post("/api/check", check_body(b64(b"not a jpeg")), "application/json",
                                      encode=False), 422, 422),
    "check-photo": (post("/api/check", check_body(b64(TINY_JPEG)), "application/json; charset=utf-8",
                         encode=False), 503, 200),
    "validate-consistent": (post("/api/validate-evidence",
                                 json.dumps({"recipe": RECIPE, "observations": OBSERVATIONS}).encode(),
                                 "application/json", encode=False), 200, 200),
    "validate-inconsistent": (post("/api/validate-evidence",
                                   json.dumps({"recipe": INVALID, "observations": OBSERVATIONS}).encode(),
                                   "application/json", encode=False), 422, 422),
}


def build():
    events = {name: case[0] for name, case in CASES.items()}
    expected = {name: {"package": case[1], "fakes": case[2]} for name, case in CASES.items()}
    return events, expected


def main():
    events, expected = build()
    for name, data in events.items():
        (HERE / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    (HERE / "expected.json").write_text(json.dumps(expected, indent=2, sort_keys=True) + "\n",
                                        encoding="utf-8")
    print(f"Wrote {len(events)} events and expected.json")


if __name__ == "__main__":
    main()
