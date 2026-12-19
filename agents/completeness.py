"""Attach repeated cooking captions and ask about uncertain sensory endpoints."""
import re

from .engine import has_banned_claim
from .cues import spoken_cue
from .hindi_notes import _summary


def _ask(step, quote, kind, question):
    step.update(question=question, questionAt=quote["at"], questionKind=kind)


def _recover(steps, segments):
    """Recover missed roasting directions only with explicit action and texture."""
    used = {e["at"] for s in steps for e in s["evidence"] if e["source"] == "speech"}
    for i, segment in enumerate(segments):
        text = segment["text"]
        if len(steps) >= 30 or segment["start"] in used or has_banned_claim(text):
            continue
        if ("?" in text or not re.search("नरम|नर्म|स[ोॉ]फ्ट", text)
                or _summary(text) != "गाजर भूनें।"):
            continue
        quote = dict(source="speech", at=segment["start"], text=text)
        steps.append(dict(id=f"roast-{i}", instruction="भूनते समय गाजर का नरमपन जाँचें।",
                          cue=spoken_cue(text) or "गाजर का नरमपन जाँचें।", evidence=[quote]))
    steps.sort(key=lambda s: s["evidence"][0]["at"])


def _attach(steps, observations):
    ends = {s["start"]: s["end"] for s in observations["segments"]}
    for caption in observations.get("captions", []):
        at = caption["at"]
        # Prefer the containing speech window. Allow a short caption lead
        # across a gap, but never attach to an ambiguous shared timestamp.
        distances = []
        for step in steps:
            for e in step["evidence"]:
                if e["source"] != "speech":
                    continue
                if e["at"] <= at < ends.get(e["at"], 0):
                    distances.append((0, step))
                elif at < e["at"] <= at + 2:
                    distances.append((e["at"] - at, step))
        if distances:
            best = min(d for d, _ in distances)
            owners = {s["id"]: s for d, s in distances if d == best}
            if len(owners) == 1:
                next(iter(owners.values())).setdefault("captions", []).append(caption)


def _review(step):
    quotes = [e for e in step["evidence"] if e["source"] == "speech"]
    if not quotes or not any(re.search("[अ-ह]", q["text"]) for q in quotes):
        return
    if spoken_cue(" ".join(q["text"] for q in quotes)) or any(spoken_cue(q["text"]) for q in quotes):
        return
    captions = step.get("captions", [])
    kinds = {c["kind"] for c in captions}
    for q in quotes:
        line = q["text"]
        if not re.search("[अ-ह]", line):
            continue
        if "गाजर" in line and re.search("नरम|नर्म|स[ोॉ]फ्ट", line):
            step["cue"] = ("सिर्फ़ समय देखकर आगे न बढ़ें। रसोइए से नरमपन की पहचान पूछें।"
                           if "नरमपन" in step["instruction"] else
                           "गाजर का नरमपन जाँचें। सिर्फ़ समय देखकर आगे न बढ़ें।")
            _ask(step, q, "texture", "दादी, दूध में पकने के बाद गाजर कैसी लगनी चाहिए?" if "दूध" in line
                 else "दादी, गाजर कितनी नरम होनी चाहिए? आप कैसे पहचानती हैं?")
            return
        if re.search(r"दूध.{0,24}(?:सूख|सुख|[दड]्राई|गाढ़)", line):
            step["cue"] = "पैन में कितना दूध बचा है, यह देखें।"
            _ask(step, q, "texture", "दादी, मेवे डालने से पहले कितना दूध बचना चाहिए?" if "मेव" in line
                 else "दादी, दूध कितना सूखना चाहिए? पैन में क्या देखकर आगे बढ़ें?")
            return
        if "चीनी" in line and re.search(r"मेल्ट|पिघल|घुल", line):
            step["cue"] = "चीनी पिघलने पर मिश्रण की नमी जाँचें।"
            _ask(step, q, "texture", "दादी, चीनी पिघलने के बाद मिश्रण कैसा दिखना चाहिए?")
            return
    if "addition" in kinds:
        names = {"raisins": "किशमिश", "almonds": "बादाम", "cashews": "काजू",
                 "walnuts": "अखरोट", "pistachios": "पिस्ता"}
        foods = [c["text"].lower().split()[-1] for c in captions if c["kind"] == "addition"]
        if foods and all(f in names for f in foods):
            items = ", ".join(names[f] for f in foods)
            if not re.search(r"नहीं|मत |ना डाल|न डाल|नी डाल", " ".join(q["text"] for q in quotes)):
                step["instruction"] = f"स्क्रीन पर मेवे डालने का निर्देश है ({items})।"
            step["cue"] = "इन कैप्शन में मात्रा नहीं दी गई है। मेवों के बारे में रसोइए की बात सुनें।"
            _ask(step, quotes[0], "amount", f"दादी, {items} में से हर एक कितना डालती हैं?")
    elif "off" in kinds:
        step["cue"] = "स्क्रीन पर आँच बंद करने का निर्देश है।"
        _ask(step, quotes[-1], "texture", "दादी, आँच बंद करने से पहले आप क्या देखती हैं?")
    elif "timer" in kinds:
        for q in quotes:
            if re.search(r"(?:घी|गी) डाल", q["text"]):
                step["cue"] = "घी डालने के बाद का समय वीडियो में सुनें और स्क्रीन पर लिखे समय से मिलाएँ।"
                _ask(step, q, "timing", "दादी, घी डालने के बाद कितनी देर और पकाती हैं?")
                return
            if re.search("कवर|ढक", q["text"]):
                _ask(step, q, "heat", "दादी, ढककर पकाते समय आँच कैसी रखती हैं?")
                return
    elif step.get("question") and re.search(r"(?:घी|गी) गरम", quotes[0]["text"]):
        _ask(step, quotes[0], "amount", "दादी, शुरू में घी कितना लेती हैं और किस चम्मच से नापती हैं?")
    elif step.get("question") and re.search(r"काज[ूु] या बादाम", quotes[-1]["text"]):
        _ask(step, quotes[-1], "amount", "दादी, सजाने के लिए कितने काजू या बादाम लेती हैं?")


def enrich(recipe, observations, *, hindi):
    steps = recipe["steps"]
    if hindi:
        _recover(steps, observations["segments"])
    _attach(steps, observations)
    if hindi:
        for step in steps:
            _review(step)
