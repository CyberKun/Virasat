"""Short review notes for long Hindi ASR windows. Keep the original quotes intact."""
import re

_FOODS = {
    "kaju": "काजू", "cashews": "काजू", "red chilli powder": "लाल मिर्च पाउडर",
    "milk": "दूध", "sugar": "चीनी", "ghee": "घी", "oil": "तेल",
    "carrot (grated)": "कद्दूकस की हुई गाजर", "carrot": "गाजर",
    "cardamom powder": "इलायची पाउडर", "khoya/ mawa": "खोया या मावा",
    "paneer": "पनीर", "butter": "मक्खन", "cream": "क्रीम", "malai (cream)": "मलाई",
    "chopped tomatoes": "कटे हुए टमाटर", "honey": "शहद", "honey (optional)": "शहद (वैकल्पिक)",
    "water": "पानी", "salt": "नमक", "flour": "आटा", "rice": "चावल",
}
_UNITS = {"tablespoon": "बड़े चम्मच", "tablespoons": "बड़े चम्मच",
          "teaspoon": "छोटे चम्मच", "teaspoons": "छोटे चम्मच",
          "cup": "कप", "cups": "कप", "tbsp": "बड़े चम्मच", "tsp": "छोटे चम्मच",
          "grams": "ग्राम", "g": "ग्राम", "kg": "किलो", "ml": "मिलीलीटर"}


def _amount(label):
    food = _FOODS.get(label["ingredient"].casefold(), label["ingredient"])
    if label["unit"] == "count":
        return f"{label['amount']} {food}"
    unit = _UNITS.get(label["unit"], label["unit"])
    if label["amount"] in ("1", "1/2", "1/4", "3/4"):
        unit = unit.replace("बड़े", "बड़ा").replace("छोटे", "छोटा")
    return f"{label['amount']} {unit} {food}"


def _summary(text):
    # Restrict imperative summaries to affirmative clauses. Do not guess times,
    # amounts or end states from phonetically similar words.
    if re.search(r"(?:^|\s)(?:मत|नहीं|नही|ना डा|न डा|नी डाल|बिना|अगर|जब तक|चाहे|चाहें|या फिर)", text):
        return None
    if re.search(r"(?:^|\s)(?:घी|गी) गरम कर", text):
        if re.search(r"गाजर को (?:भून|बून)", text):
            return "घी गरम करें और गाजर भूनें।"
        return "घी गरम करें।"
    if re.search(r"गाजर को[^।.!?]{0,65}(?:भून|बून)", text):
        return "गाजर भूनें।"
    for food in ("दूध", "चीनी", "घी", "नमक", "पानी", "तेल", "चावल", "आटा", "गाजर"):
        if re.search(rf"(?:^|\s)(?:डाल देंगे {food}|{food} डाल (?:दें|दे))", text):
            return f"{food} डालें।"
    if re.search(r"(?:काजू|काजु) या बादाम डाल", text):
        return "काजू या बादाम डालें।"
    if re.search(r"(?:दूद|दूध) डालने.{0,32}(?:मिक्स|मिखस) कर", text):
        return "दूध डालने के बाद अच्छी तरह मिलाएँ।"
    if re.search(r"(?:कवर|ढक|कबर) कर.{0,30}पक(?:ा|ने)", text):
        return "पैन ढककर पकाएँ।"
    if re.search(r"पकने दे.{0,50}(?:मिक्स|मिखस) कर", text):
        return "पकने दें और बीच में मिलाएँ।"
    if re.search(r"(?:चलाते|हिलाते) रह", text):
        return "बीच-बीच में चलाते रहें।"
    return None


def _topic(text):
    """Neutral replay targets for alternatives, exclusions and unclear audio."""
    for pattern, topic in (
        ("पिस्ता.{0,20}नहीं", "मेवों में पिस्ते के बारे में सलाह सुनें।"),
        ("मावा या खोया", "मावा या खोया कब डालना है, सुनें।"),
        ("गैस को", "गैस की सेटिंग की पुष्टि करें।"),
        ("(?:घी|गी) डाल", "घी डालने का विकल्प दोबारा सुनें।"),
        ("रेस्पी|रेस्पे|रेसिपी", "रेसिपी के बारे में रसोइए की बात सुनें।"),
        ("नहीं|मत |नी डाल", "क्या नहीं करना है, यह दोबारा सुनें।"),
    ):
        if re.search(pattern, text):
            return topic
    return None


def clarify(recipe, observations):
    """Edit display text only. Never use the summary to select or verify frames."""
    ends = {s["start"]: s["end"] for s in observations["segments"]}
    for step in recipe["steps"]:
        text = step["instruction"]
        if not re.search("[अ-ह]", text):
            continue
        cues = {
            "Replay the cook's words to confirm this instruction.": "मूल आवाज़ में समय और तरीका दोबारा सुनें।",
            "Listen for what to stop or avoid before continuing.": "क्या रोकना या नहीं करना है, यह दोबारा सुनें।",
        }
        if step["cue"].startswith("A nearby frame also suggests this action."):
            step["cue"] = "वीडियो में यह क्रिया दिखती है। मात्रा और समय अलग से जाँचें।"
        else:
            step["cue"] = cues.get(step["cue"], step["cue"])
        if len(text) < 55 and "\ufffd" not in text:
            continue
        quotes = [e for e in step["evidence"] if e["source"] == "speech"]
        labels = [x for x in observations.get("measurements", [])
                  if any(e["at"] <= x["at"] < ends.get(e["at"], 0) for e in quotes)]
        # A noisy transcript may combine separate sentences or negate an action.
        # In that case show a neutral listening prompt, never reverse the advice.
        screen = (" स्क्रीन पर " + " और ".join(map(_amount, labels)) + "।") if labels else ""
        if screen and text.endswith(screen):
            continue  # already clarified; do not repeat the screen reading
        summary = _summary(text)
        if not summary and re.search(r"चलाते रहना है ताक[िी] दूध.{0,12}जले नहीं", text) and not re.search(r"मत |नहीं चलाते", text):
            summary = "दूध जलने से बचाने के लिए बीच-बीच में चलाते रहें।"
        if (not summary and len(quotes) > 1 and "गरम करेंगे" in quotes[0]["text"]
                and all(not re.search("गरम|भून|बून|मत |नहीं कर", q["text"]) for q in quotes[1:])):
            summary = _summary(quotes[0]["text"])
        summary = summary or _topic(text)
        if not summary and not labels:
            continue  # retain unsupported phrases rather than invent a direction
        # A label describes a screen reading. Do not erase the spoken
        # direction or tell the cook to add that item at this moment.
        if not summary:
            if "\ufffd" in text:
                summary = "इस चरण का तरीका दोबारा सुनें।"
            else:
                summary = text.rstrip("।. ") + "।"
        summary += screen
        step["instruction"] = summary
