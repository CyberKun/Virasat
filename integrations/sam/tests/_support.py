"""Shared helpers for the offline SAM tests. Puts integrations/sam/src on sys.path."""
import base64
import json
import sys
from pathlib import Path

SAM = Path(__file__).resolve().parents[1]
REPO = SAM.parents[1]
SRC = SAM / "src"
EVENTS = SAM / "events"
for entry in (str(SRC), str(EVENTS), str(SAM)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from virasat_sam.adapter import Adapter, NoDirections, Operations  # noqa: E402


def load_event(name):
    return json.loads((EVENTS / f"{name}.json").read_text(encoding="utf-8"))


def expected():
    return json.loads((EVENTS / "expected.json").read_text(encoding="utf-8"))


def body(result):
    return json.loads(result["body"])


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


class FakeOps:
    """TEST DOUBLE. Successful analyze/check results here are fabricated fixtures
    used only to exercise the adapter; they are not model output."""

    def __init__(self, analyze=None, check=None):
        self.calls = []
        self._analyze = analyze
        self._check = check

    def analyze(self, path, workdir, *, mode, hindi):
        self.calls.append(("analyze", path, workdir, mode, hindi, path.read_bytes()))
        if self._analyze:
            return self._analyze(path, workdir)
        return {"title": "FAKE adapter fixture", "sample": False, "steps": []}

    def check(self, step, jpeg):
        self.calls.append(("check", step, jpeg))
        if self._check:
            return self._check(step, jpeg)
        return {"decision": "uncertain", "reason": "FAKE fixture", "action": "FAKE fixture"}

    def validate(self, recipe, observations):
        import core  # real validator from the repository
        core.validate(recipe, observations)

    @staticmethod
    def words(value):
        import core
        return core.words(value)

    def operations(self):
        return Operations(analyze=self.analyze, check=self.check, validate=self.validate, words=self.words)
