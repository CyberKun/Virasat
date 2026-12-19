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
_NUM = r"(?:\d{1,4} +)?\d{1,3}/[1-9]\d?|\d{1,4}(?:\.\d{1,2})?|[½¼¾⅓⅔]"
_AMOUNT = rf"(?P<amount>{_NUM}) *(?P<unit>{_UNIT})"
_FOOD = r"(?P<food>[A-Za-z][A-Za-z ()/'-]{1,52})"
_PATTERNS = [re.compile(pattern, re.I) for pattern in (
    rf"{_FOOD}\s*[-:–]\s*{_AMOUNT}",
    rf"(?:add |use )?{_AMOUNT}\s+(?:of )?{_FOOD}",
)]


def parse_label(line):
    line = " ".join(line.strip(" .|").split())
    for pattern in _PATTERNS:
        match = pattern.fullmatch(line)
        if not match:
            continue
        food = match['food'].strip()
        amount = match['amount']
        if (not amount.split("/")[0].strip("0. ") or len(food.split()) > 6
                or re.search(r"\b(?:and|or|plus|each)\b", food, re.I)):
            continue
        if re.search(r"\b(?:for|cook|heat|minutes?|stir|seconds?|wait|mix|serve)\b", food, re.I):
            continue
        return dict(ingredient=food, amount=amount, unit=match['unit'].lower())
    return None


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
