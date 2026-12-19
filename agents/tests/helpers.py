"""Shared test data. All media here is synthetic: tiny JPEG headers, no real photos."""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def jpeg(width=640, height=480, filler=b"synthetic"):
    """Smallest byte string our JPEG checks accept: SOI, SOF0 header, payload, EOI."""
    sof = (b"\xff\xc0\x00\x11\x08" + height.to_bytes(2, "big") + width.to_bytes(2, "big")
           + b"\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01")
    return b"\xff\xd8" + sof + filler + b"\xff\xd9"


try:
    from PIL import Image as _Image
except ImportError:  # the agents venv has no Pillow
    _Image = None
HAVE_PIL = _Image is not None


def photo(kind="normal", width=320, height=240, seed=7):
    """A decodable synthetic photo when Pillow exists, otherwise a header-only JPEG.

    kind: "normal" (textured, mid brightness), "dark", "bright" or "flat".
    Header-only JPEGs are at most 640 px, which rescue sends without shrinking.
    """
    if not HAVE_PIL:
        return jpeg(min(width, 640), min(height, 480), filler=f"{kind}-{seed}".encode())
    import io
    import random
    rnd = random.Random(seed)
    low, high = {"normal": (40, 220), "dark": (0, 25), "bright": (240, 255), "flat": (128, 128)}[kind]
    table = bytes(low + b % (high - low + 1) for b in range(256))
    data = rnd.randbytes(width * height * 3).translate(table)
    out = io.BytesIO()
    _Image.frombytes("RGB", (width, height), data).save(out, "JPEG", quality=80)
    return out.getvalue()


def observations():
    return json.loads((ROOT / "contracts" / "observations.json").read_text(encoding="utf-8"))


def write_frames(workdir: Path, obs: dict):
    for f in obs["frames"]:
        (workdir / f["path"]).write_bytes(jpeg(filler=f"frame-{f['at']}".encode()))


OBSERVE = {
    "dish": "gajar ka halwa",
    "frames": [{
        "frame_id": "F1", "quality": "clear",
        "visible": "The spatula exposes a strip of pan. No puddle forms.",
        "free_liquid": "none", "colour": "orange", "texture": "thick", "action": "drawing a spatula", "gesture": "",
    }],
    "alignments": [{"segment_id": "S2", "frame_ids": ["F1"], "relation": "supports", "note": "trail visible"}],
}

COMPOSE = {
    "title": "Gajar ka halwa",
    "steps": [
        {"instruction": "Soften the grated carrots in ghee.", "cue": "The shreds bend easily and look glossy.",
         "speech": [{"segment_id": "S1", "quote": "Gajar ko thoda naram hone do."}], "visual": [], "question": ""},
        {"instruction": "Add milk and stir. Wait before adding sugar.",
         "cue": "A spatula drawn through the carrots leaves a trail without milk rushing back.",
         "speech": [{"segment_id": "S2", "quote": "Jab aisa ho jaaye tab cheeni daalna."}], "visual": ["F1"],
         "question": ""},
        {"instruction": "Stir in sugar to taste.", "cue": "The sugar melts into the carrots.",
         "speech": [{"segment_id": "S3", "quote": "Bas itni si cheeni."}], "visual": [], "question": ""},
    ],
}

VERIFY = {"steps": [
    {"step": 1, "verdict": "supported", "unsupported_claims": "", "conflict": "", "question": ""},
    {"step": 2, "verdict": "supported", "unsupported_claims": "", "conflict": "", "question": ""},
    {"step": 3, "verdict": "supported", "unsupported_claims": "", "conflict": "",
     "question": "How much sugar did you use for this batch?"},
]}

ASSESS = {
    "shows_food_in_pan": True, "matches_step_dish": "yes", "image_quality": "clear", "quality_issues": [],
    "free_liquid": "pooling", "colour": "pale orange", "texture": "loose shreds", "moisture": "wet",
    "consistency": "runny", "cue_met": "no", "problem": "none", "decision": "continue",
    "reason": "Milk pools around the carrot shreds.",
    "action": "Keep stirring over gentle heat. Check the trail again before adding sugar.",
}


def demo_step(step_id="s2"):
    demo = json.loads((ROOT / "contracts" / "demo.json").read_text(encoding="utf-8"))
    return next(s for s in demo["steps"] if s["id"] == step_id)


HALWA_STEP = demo_step("s2")  # "Add milk and stir. Wait before adding sugar." + spatula-trail cue


def answer(**lines):
    """Build a Cooking Rescue plain-text reply; keys are field names, in order."""
    return {"text": "\n".join(f"{k.upper()}: {v}" for k, v in lines.items()) + "\n", "truncated": False}


# Simulated qwen-style replies for the halwa milk-reduction step (s2).
WET = answer(view="clear", food="yes", match="yes", liquid="pooling", look="wet", cue="no", problem="none",
             seen="Grated carrots sit in milk that pools around the shreds.")
DRY = answer(view="clear", food="yes", match="yes", liquid="none", look="moist", cue="yes", problem="none",
             seen="The spatula leaves an open trail through thick orange carrots.")
STEAM = answer(view="steam", food="yes", match="unclear", liquid="little", look="wet", cue="unclear",
               problem="unclear", seen="Steam covers most of the pan.")
PASTA = answer(view="clear", food="yes", match="no", liquid="none", look="moist", cue="no", problem="none",
               seen="Fresh pasta dough on a wooden board.")


class FakeProvider:
    """Records every call and replies from a per-role table (dict, callable or exception)."""

    def __init__(self, **replies):
        self.replies = {"observe": OBSERVE, "compose": COMPOSE, "verify": VERIFY, "assess": ASSESS, "rescue": WET}
        self.replies.update(replies)
        self.calls = []

    def __call__(self, role, system, content):
        self.calls.append((role, system, content))
        reply = self.replies[role]
        if isinstance(reply, Exception):
            raise reply
        if callable(reply):
            return reply(content)
        return copy.deepcopy(reply)

    def roles(self):
        return [c[0] for c in self.calls]
