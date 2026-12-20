"""Read repeated English ingredient labels from the lower fifth of a cooking clip.

OCR is separate from speech, action matching and model input. Images are
processed in memory with a local Tesseract executable, never sent to a service.
"""
from __future__ import annotations

import csv
import io
import os
from pathlib import Path
import re
import shutil
import subprocess

_UNIT = (r"cups?|tbsp|tsp|tablespoons?|teaspoons?|grams?|gms?|kg|g|ml|litres?|"
         r"liters?|milliliters?|ounces?|oz|pinch(?:es)?|pieces?")
_NUM = r"\d{1,2} ?[½¼¾⅓⅔]|(?:\d{1,4} +)?\d{1,3}/[1-9]\d?|\d{1,4}(?:\.\d{1,2})?|[½¼¾⅓⅔]"
_AMOUNT = rf"(?P<amount>(?:{_NUM})(?: *[-–] *(?:{_NUM}))?) *(?P<unit>{_UNIT})"
_FOOD = r"(?P<food>[A-Za-z][A-Za-z ()/'-]{1,52})"
_PATTERNS = [re.compile(pattern, re.I) for pattern in (
    rf"{_FOOD}\s*[-:–]\s*{_AMOUNT}",
    rf"(?:add |use )?{_AMOUNT}\s+(?:of )?{_FOOD}",
)]
_VULGAR = {"½": .5, "¼": .25, "¾": .75, "⅓": 1 / 3, "⅔": 2 / 3}
# Nutrition cards, prices and channel overlays also pair a number with g or cups.
_NOT_FOOD = re.compile(
    r"\b(?:proteins?|fats?|carbs?|carbohydrates?|fib(?:re|er)|sodium|calories?|kcal|cholesterol|"
    r"energy|total|net|wt|weight|price|rs|mrp|subscribe|like|share|episode|day|step|part|"
    r"serves|servings?|video|views|no|not|never|without|avoid|skip|don['’]?t|if|unless)\b", re.I)


def _value(amount):
    total = 0.0
    for part in amount.split():
        if part[-1] in _VULGAR:
            total += _VULGAR[part[-1]]
            part = part[:-1]
        if "/" in part:
            top, bottom = part.split("/")
            total += int(top) / int(bottom)
        elif part:
            total += float(part)
    return total


def _amount(raw):
    """Normalise spacing only: "1 ½" -> "1½", "1 – 2" -> "1-2". None if invalid."""
    amount = re.sub(r"(\d) ([½¼¾⅓⅔])", r"\1\2", re.sub(r" *[-–] *", "-", raw))
    parts = [_value(part) for part in amount.split("-")]
    if min(parts) <= 0 or (len(parts) == 2 and parts[0] >= parts[1]):
        return None
    return amount


def parse_label(line):
    line = " ".join(line.strip(" .|:–—_\\~;").split())
    # Keep an optional marker with the ingredient it qualifies.
    optional = re.fullmatch(r"(.+?)(?:[ ,]*\(optional\)|[ ,]+optional)", line, re.I)
    if optional and "optional" not in optional[1].casefold():
        item = _parse_label(optional[1])
        if item:
            item["ingredient"] += " (optional)"
            return item
    return _parse_label(line)


def _parse_label(line):
    span = re.fullmatch(r"(?:grinding |add )?([1-9]\d?)\s*[-–]\s*([1-9]\d?) (kaju|cashews|almonds|raisins|walnuts|dates)", line, re.I)
    if span and int(span[1]) < int(span[2]):
        return dict(ingredient=span[3], amount=f"{span[1]}-{span[2]}", unit="count")
    line = re.sub(r"^[-~ ]+(?=add )", "", line, flags=re.I)
    if re.match(r"add ", line, re.I):
        line = re.sub(r"\s+to (?:the )?pan$", "", line, flags=re.I)
    counted = re.fullmatch(r"add ([1-9]\d?) (chopped|sliced|diced|whole) ([a-z]{3,24})", line, re.I)
    if counted and counted[3].casefold() in {"tomatoes", "onions", "potatoes", "carrots", "chillies", "eggs"}:
        return dict(ingredient=f"{counted[2]} {counted[3]}", amount=counted[1], unit="count")
    for pattern in _PATTERNS:
        match = pattern.fullmatch(line)
        if not match:
            continue
        food = match['food'].strip()
        amount = _amount(match['amount'])
        if (food.count("(") != food.count(")") or amount is None or len(food.split()) > 6
                or re.search(r"\b(?:and|or|plus|each)\b", food, re.I) or _NOT_FOOD.search(food)):
            continue
        if re.search(r"\b(?:for|cook|heat|minutes?|stir|seconds?|wait|mix|serve|to|pan|the|of)\b", food, re.I):
            continue
        return dict(ingredient=food, amount=amount, unit=match['unit'].lower())
    return None


def brief_pour(label, segment):
    """A spoonful of liquid may be poured just before its caption appears."""
    if (label.get("unit") not in {"teaspoon", "teaspoons", "tablespoon", "tablespoons", "tsp", "tbsp"}
            or not segment["start"] <= label["at"] < label["confirmedAt"] <= segment["end"]):
        return False
    liquids = {"oil": "oil|तेल|ऑयल", "water": "water|पानी", "milk": "milk|दूध",
               "ghee": "ghee|घी", "vinegar": "vinegar|सिरका"}
    names = liquids.get(label["ingredient"].casefold())
    return bool(names and re.search(rf"(?:^|\s)(?:{names})(?=\s|[.,।]|$)", segment["text"], re.I))


def executable():
    path = shutil.which("tesseract")
    if not path and os.name == "nt":
        default = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tesseract-OCR/tesseract.exe"
        if default.is_file():
            path = str(default)
    return path


def text_strip(band):
    """Locate a dense line of light lettering over a dark background."""
    import numpy as np
    a = np.asarray(band)
    left, right = band.width // 10, 9 * band.width // 10
    bright = a[:, left:right] > 196
    transitions = (bright[:, 1:] != bright[:, :-1]).sum(axis=1)
    y = int(np.argmax(np.convolve(transitions, np.ones(5), "same")))
    if y < 10 or transitions[y] < 12:
        return None
    x = np.flatnonzero(bright[y-4:y+5].sum(axis=0) > 1)
    if len(x) < 35:
        return None
    group = max(np.split(x, np.where(np.diff(x) > 16)[0] + 1), key=len)
    if len(group) < 35:
        return None
    lo, hi = int(group[0]) + left, int(group[-1]) + left
    if (a[y-5:y+6, lo:hi] < 145).mean() < 0.27:
        return None
    # Drop the vertical borders of a framed subtitle, but keep unboxed text.
    if (a[y-8:y+8, lo] > 196).sum() >= 13:
        lo += 4
    if (a[y-8:y+8, hi] > 196).sum() >= 13:
        hi -= 4
    return band.crop((lo, y-11, hi+1, y+10))


def large_strip(band):
    """Keep tall captions across the full width, including left-aligned amounts."""
    import numpy as np
    mask = np.asarray(band) > 205
    edges = (mask[:, 1:] != mask[:, :-1]).sum(axis=1)
    if np.count_nonzero(edges >= 18) < 20:
        return None
    crop = band.crop((0, round(band.height * .13), band.width, round(band.height * .84)))
    def line(top, bottom, width):
        return band.crop((0, round(top * band.height), band.width,
                          round(bottom * band.height))).resize((width, 31))
    # Two-line cards may put a count entirely below the main subtitle.
    lower = line(.594, 1, 530) if (edges[round(.72 * band.height):] >= 12).sum() >= 6 else None
    return (crop.resize((328, 31)), crop.point(lambda v: 255 if v > 215 else 0).resize((328, 31)),
            line(.22, .78, 500), line(.235, .8125, 550), lower)


def scan_large(binary, samples):
    # Alternate crop is a separate pass. Two reads of one frame cannot
    # establish a repeated label. Sample across the entire video.
    rows = []
    for start in range(0, len(samples), 24):
        batch = samples[start:start+24]
        lines = read_batch(binary, [pair[0] for _, pair in batch], scale=3, threshold=240)
        retry = [i for i, line in enumerate(lines) if re.search(r"\d", line)]
        if retry:
            other = read_batch(binary, [batch[i][1][1] for i in retry], scale=3, threshold=195)
            for i, second in zip(retry, other):
                if not parse_label(lines[i]) and parse_label(second):
                    lines[i] = second
        # Prefer the wider crop for spelling. Keep just one reading per timestamp.
        for column, threshold in ((2, 248), (3, 240), (4, 220)):
            ids = [i for i, (_, pair) in enumerate(batch)
                   if len(pair) > column and pair[column] is not None
                   and (column == 4 or i in retry and (column == 2 or not parse_label(lines[i])))]
            if ids:
                extra = read_batch(binary, [batch[i][1][column] for i in ids], threshold=threshold)
                for i, line in zip(ids, extra):
                    if parse_label(line) and (column == 2 or not parse_label(lines[i])):
                        lines[i] = line
        rows.extend((at, line) for (at, _), line in zip(batch, lines))
    return confirmed(rows)


def read_batch(binary, strips, *, scale=2, threshold=220):
    from PIL import Image
    height = 36 * scale
    sheet = Image.new("L", (max(s.width for s in strips)*scale+40, height*len(strips)), 255)
    for index, strip in enumerate(strips):
        ink = strip.resize((strip.width * scale, strip.height * scale)).point(
            lambda v: max(0, min(255, (threshold-v)*4)))
        sheet.paste(ink, (20, index*height+14))
    buf = io.BytesIO()
    sheet.save(buf, "PNG")
    result = subprocess.run([binary, "stdin", "stdout", "-l", "eng", "--psm", "6", "tsv"],
                            input=buf.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            timeout=15, check=True, env=dict(os.environ, OMP_THREAD_LIMIT="1"))
    words = [[] for _ in strips]
    for row in csv.DictReader(io.StringIO(result.stdout.decode("utf8")), delimiter="\t", quoting=csv.QUOTE_NONE):
        if row["level"] == "5":
            index = (int(row["top"]) + int(row["height"])//2) // height
            if 0 <= index < len(words):
                words[index].append(row["text"])
    return [" ".join(line) for line in words]


def _confirmed(rows, parse):
    """Require agreement at two distinct timestamps within the same label."""
    previous, labels = {}, []
    for at, raw in rows:
        item = parse(raw)
        if not item:
            continue
        key = tuple(v.casefold() for v in item.values())
        last = previous.get(key)
        if last is None or at - last[1] > 2:
            previous[key] = [at, at, False]
        elif at > last[1]:
            last[1] = at
            if not last[2]:
                labels.append(dict(at=last[0], confirmedAt=at, **item))
                last[2] = True
    return labels[:48]


def confirmed(rows):
    return _confirmed(rows, parse_label)


def cooking_caption(line):
    """Accept only a bounded set of cooking instructions, never arbitrary subtitles."""
    text = " ".join(line.strip(" .|").split())
    timer = re.fullmatch(r"cook (?:it )?for ([1-9]\d?)(?:\s*[-–]\s*([1-9]\d?))? (mins?|minutes?|seconds?|secs?)", text, re.I)
    if timer:
        low, high, _ = timer.groups()
        if high and int(high) <= int(low):
            return None
        return dict(kind="timer", text=text)
    if re.fullmatch(r"add (?:raisins|almonds|cashews|pistachios|walnuts|dates|nuts|salt|pepper|water|milk|sugar|ghee|oil)", text, re.I):
        return dict(kind="addition", text=text)
    if re.fullmatch(r"(?:mix|stir) (?:it )?well", text, re.I):
        return dict(kind="mix", text=text)
    if re.fullmatch(r"(?:turn|switch) off the (?:flame|heat|stove)", text, re.I):
        return dict(kind="off", text=text)
    return None


def confirmed_captions(rows):
    return _confirmed(rows, cooking_caption)


def scan(binary, samples, *, captions=None):
    rows = []
    for i in range(0, len(samples), 24):
        batch = samples[i:i+24]
        strips = [s for _, s in batch]
        lines = read_batch(binary, strips)
        # Retry unreadable units at a second scale. Never autocorrect a unit.
        retry = [j for j, line in enumerate(lines) if re.search(r"\d", line)
                 and not parse_label(line) and not cooking_caption(line)]
        if retry:
            revised = read_batch(binary, [strips[j] for j in retry], scale=3, threshold=210)
            for j, line in zip(retry, revised):
                lines[j] = line
        rows.extend((t, line) for (t, _), line in zip(batch, lines))
    if captions is not None:
        captions.extend(confirmed_captions(rows))
    return confirmed(rows)
