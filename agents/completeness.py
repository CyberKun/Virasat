"""Attach repeated cooking captions and ask about uncertain sensory endpoints."""
import re

from media.directions import classify, named_measurement
from .engine import has_banned_claim
from .cues import spoken_cue
from .hindi_notes import _FOODS, _summary, _topic
from .ingredients import foods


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
                attached = next(iter(owners.values())).setdefault("captions", [])
                if caption not in attached:  # enrichment may run twice
                    attached.append(caption)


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


# These are the only draft placeholders that may be replaced. Preserve
# recipe-specific questions, user text and verbatim stopping cues.
_DRAFT_QUESTIONS = {
    "How much did the cook mean here?": "amount",
    "Which ingredients and amounts did the cook mean?": "unpaired",
    "What should I look for before moving on?": "texture",
}
_PROMPTS = {
    "amount": ("Dadi, how much do you add here?", "दादी, आप यहाँ कितनी मात्रा डालती हैं?",
               "Dadi, aap yahan kitna daalti hain?"),
    "unpaired": ("Dadi, which amount goes with each ingredient?", "दादी, कौन सी मात्रा किस सामग्री की है?",
                 "Dadi, kis cheez ki kitni matra hai?"),
    "texture": ("Dadi, what tells you to move on to the next step?", "दादी, आप कैसे पहचानती हैं कि अब आगे बढ़ना है?",
                "Dadi, aap kaise pehchaanti hain ki ab aage badhna hai?"),
    "heat": ("Dadi, what heat do you use here?", "दादी, यहाँ आँच कैसी रखती हैं?",
             "Dadi, yahan aanch kaisi rakhti hain?"),
    "timing": ("Dadi, how long do you cook it at this stage?", "दादी, इस चरण में कितनी देर पकाती हैं?",
               "Dadi, yahan kitni der pakaati hain?"),
}


# An unclear duration ("thodi der", "for a bit") asks about time, not amount.
_VAGUE_TIME = re.compile(r"(?:थो(?:ड़|ड़)ी\s+(?:सी\s+)?|कुछ\s+)देर"
                         r"|\b(?:(?:thodi|thori|kuch)\s+(?:si\s+)?der|for\s+a\s+(?:little\s+)?(?:bit|while)"
                         r"|a\s+while|briefly)\b", re.I)


def _label_support(quotes, text, labels_by_start):
    """A quantity can resolve only its own food in the same speech window."""
    spoken = foods(text)
    labels = [(q, label) for q in quotes for label in labels_by_start.get(q["at"], [])]
    if not labels:
        return None
    for q, label in labels:
        name = (label.get("ingredient") or "").casefold().removesuffix(" (optional)")
        if not name or not label.get("amount"):
            continue
        target = foods(name)
        if target and len(target) == 1 and target == spoken == foods(q["text"]):
            return "match"
        if not target and not spoken and (name in q["text"].casefold().split() or
                                          (_FOODS.get(name) and _FOODS[name] in q["text"])):
            return "match"
    if spoken and all(label.get("ingredient") for _, label in labels):
        return "other"
    return "unknown"


def _time_only(text, info):
    return bool(info["vague"] and _VAGUE_TIME.search(text)
                and not classify(_VAGUE_TIME.sub(" ", text))["vague"])


def _fallback(step, hindi, labels_by_start):
    previous = step.get("question")
    if previous and previous not in _DRAFT_QUESTIONS:
        return
    quotes = [e for e in step["evidence"] if e["source"] == "speech"]
    if not quotes:
        return
    text = " ".join(q["text"] for q in quotes)
    info = classify(text)
    if info["negated"] or "?" in text or has_banned_claim(text):
        if previous:
            step.pop("question")
        return
    kind = _DRAFT_QUESTIONS.get(previous)
    support = _label_support(quotes, text, labels_by_start)
    if kind in (None, "amount") and _time_only(text, info):
        kind = "timing"
    if kind == "amount" and support == "match":
        step.pop("question")
        return
    if not kind:
        if (spoken_cue(text) or step.get("captions")
                or support in ("match", "unknown")
                or step["instruction"] == _topic(text)):
            # A label or a neutral replay note is not proof of a missing amount.
            # A label for a different named food does not answer this one.
            return
        if len(quotes) > 1 and not info["vague"] and not info["measurement"]:
            return
        if info["vague"]:
            kind = "amount"
        elif info["measurement"] and not named_measurement(text):
            kind = "unpaired"
        elif info["action"] in ("add", "pour") and not info["measurement"]:
            kind = "amount"
        elif info["action"] == "reduce":
            kind = "texture"
        elif info["action"] == "heat":
            if _VAGUE_TIME.search(text):
                kind = "timing"
            elif not re.search(r"आँच|आंच|°|\b(?:aanch|low|medium|high|flame|degrees?)\b", text, re.I):
                kind = "heat"
    if not kind:
        return
    language = 0
    if re.search("[अ-ह]", text):
        language = 1
    elif re.search(r"\b(?:thod[ai]|itn[ai]|daal\w*|garam|karo|paani|namak|pakao|aanch|doodh|chammach)\b", text, re.I):
        language = 2
    elif hindi:
        language = 1
    # Prefer the quote containing the ambiguity over an earlier grouped action.
    details = [(q, classify(q["text"])) for q in quotes]
    anchor = None
    if kind == "timing":
        anchor = next((q for q in quotes if _VAGUE_TIME.search(q["text"])), None)
    elif kind == "heat":
        anchor = next((q for q, detail in details if detail["action"] == "heat"), None)
    anchor = anchor or next((q for q, detail in details if detail["vague"]), None)
    if not anchor:
        anchor = next((q for q, detail in details if detail["measurement"]
                       and not named_measurement(q["text"])), None)
    if not anchor:
        anchor = next((q for q, detail in details if detail["action"]), quotes[0])
    _ask(step, anchor, "amount" if kind == "unpaired" else kind, _PROMPTS[kind][language])


def enrich(recipe, observations, *, hindi):
    steps = recipe["steps"]
    if hindi:
        _recover(steps, observations["segments"])
    _attach(steps, observations)
    labels_by_start = {}
    for segment in observations["segments"]:
        labels = [label for label in observations.get("measurements", [])
                  if segment["start"] <= label["at"] < segment["end"]]
        if labels:
            labels_by_start.setdefault(segment["start"], []).extend(labels)
    for step in steps:
        if hindi:
            _review(step)
        _fallback(step, hindi, labels_by_start)
