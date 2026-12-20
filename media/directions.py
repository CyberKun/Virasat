"""Rule-based reading of spoken cooking directions (Hindi, Hinglish, English).

    classify(text) -> {"action": str | None, "vague": bool,
                       "negated": bool, "measurement": bool}
    group_segments(segments) -> list[list[dict]]

Pure Python, no third-party dependencies, no model. Unicode normalisation and
spelling folding happen on a private copy used only for matching. The
caller's text and segment dicts are never changed.

Field meanings
--------------
action       The cooking action of the instruction's main clause: mix, pour,
             knead, roll, chop, add, heat, reduce, other (a recognised kitchen
             verb outside those groups: wash, soak, cover, serve, grind, wait)
             or None when no kitchen verb is present ("Ek chutki elaichi",
             "Namak swaad anusaar"). A main clause wins over a condition
             ("jab tak ... tab tak chalate rehna" -> mix). Inside a clause a
             finite verb wins over a participle ("bhuna jeera daalo" -> add)
             or a conjunctive form ("kaat ke daal do" -> add).
negated      The text tells the cook not to do the action, or to stop it
             ("mat daalna", "do not add", "gas band kar do", "stop stirring").
             Negation inside an until-clause ("jab tak doodh sukh nahi
             jaata") or a purpose or consequence clause ("so it doesn't
             stick", "warna jal jayega") does not count. A negated stop
             ("don't stop stirring", "gas band mat karna") means keep doing
             it and is not negated. If any clause is negated the whole text
             is, so a negative instruction is never hidden behind a positive
             one ("pyaz daalo, mirch mat daalna" -> negated).
vague        An amount or target state is given only by an imprecise or
             pointing word: thoda, itna, zyada, kam, andaze se, to taste,
             "aisa colour", "this much", or a range ("ek dedh katori",
             "2-3 chammach"). Imprecise durations ("thodi der") and flame
             levels ("kam aanch") are not vague amounts.
measurement  A number or article with a unit or countable ingredient
             ("do chammach", "ek chutki", "half a cup", "two onions",
             "mutthi bhar"). Durations, whistles and repetitions ("5 minute",
             "3 seeti", "do baar") are not measurements. True does not mean
             the amount is standard: katori, glass and chammach sizes vary
             between households.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re
import unicodedata

ACTIONS = ("mix", "pour", "knead", "roll", "chop", "add", "heat", "reduce", "other")
MAX_CHARS = 4000

# ------------------------------------------------------------ normalisation

_DEV_DIGITS = {ord(c): str(i) for i, c in enumerate("०१२३४५६७८९")}
_TOKEN = re.compile(r"[0-9]+(?:[./][0-9]+)?|[½¼¾⅓⅔]|[a-z]+|[\u0900-\u0963\u0971-\u097f]+"
                    r"|[,;.!?:\u0964\u0965]|[-\u2013]")
BOUNDARY = {",", ";", ".", "!", "?", ":", "\u0964", "\u0965"}
TERMINAL = {".", "!", "?", "\u0964", "\u0965"}


def normalise(text: str) -> str:
    """Matching form only: NFKC, Latin accents dropped, Devanagari nukta and
    chandrabindu folded, zero-width joiners and apostrophes removed, case
    folded, Devanagari digits as ASCII."""
    s = unicodedata.normalize("NFKC", text).replace("\u2044", "/")
    out, prev_latin = [], False
    for ch in unicodedata.normalize("NFD", s):
        if unicodedata.combining(ch) and prev_latin:
            continue
        out.append(ch)
        if not unicodedata.combining(ch):
            prev_latin = ch.isascii() and ch.isalpha()
    s = "".join(out).replace("\u093c", "")
    s = unicodedata.normalize("NFC", s).replace("\u0901", "\u0902")
    s = re.sub("[\u200b-\u200d\u2060\ufeff'\u2018\u2019`]", "", s)
    return s.casefold().translate(_DEV_DIGITS)


def skel(token: str) -> str:
    """Fold Romanised spelling variants: cheeni/chini, daal/dal, doodh/dudh,
    zyada/jyada, warna/varna, phir/fir, chammach/chamach, kaat/kat."""
    if not token.isascii():
        return token
    t = token.replace("ee", "i").replace("oo", "u").replace("w", "v")
    t = t.replace("z", "j").replace("ph", "f").replace("q", "k")
    return re.sub(r"(.)\1+", r"\1", t)


def tokens(text: str) -> list[str]:
    # "1½" would become "11/2" under NFKC. Keep the whole number separate, and
    # never fold digits as spelling ("200" is not "20").
    text = re.sub(r"(?<=[0-9\u0966-\u096f])(?=[½¼¾⅓⅔])", " ", text[:MAX_CHARS])
    return [t if t[0].isdigit() else skel(t) for t in _TOKEN.findall(normalise(text))]


def S(*words: str) -> frozenset:
    return frozenset(skel(normalise(w)) for w in words)


def P(*phrases: str) -> list[tuple]:
    return [tuple(skel(normalise(w)) for w in p.split()) for p in phrases]


# ------------------------------------------------------------------ lexicon

# Auxiliaries that complete a bare Hindi stem ("daal do", "bhun lo").
ACTION_AUX = S("do", "de", "dein", "den", "dena", "deni", "dijiye", "dijie", "diya", "diye",
               "lo", "le", "lein", "len", "lena", "leni", "lijiye", "lijie", "liya",
               "rahe", "raho", "rehna", "rahna", "rahiye", "rehiye", "rahen", "rakho",
               "dete", "lete", "jao", "jaiye", "denge", "lenge", "dunga", "lunga",
               "देंगे", "लेंगे",
               "दो", "दें", "दे", "दीजिए", "दीजिये", "दिया", "देना", "लो", "लें", "ले", "लीजिए",
               "लीजिये", "लिया", "लेना", "रहें", "रहो", "रहना", "रहिए", "रहिये", "जाओ")
CONJ_AUX = S("ke", "kar", "karke", "kr", "के", "कर", "करके")
LIGHT_AUX = S("karo", "kar", "kare", "karein", "karen", "karna", "kariye", "karie", "kijiye",
              "karte", "karke", "kardo", "karlo", "karde", "kro", "krdo", "krna", "karenge",
              "karege", "karunga", "karungi", "karoge", "करेंगे", "करूंगा", "करोगे",
              "करें", "करो", "कर", "करना", "कीजिए", "कीजिये", "करिए", "करते", "करके", "करे")
STATE_AUX = S("ho", "hone", "hota", "hoti", "hote", "hojaye", "hojae", "jaye", "jae", "jaen",
              "jata", "jati", "jate", "jane", "jaega", "jayega", "gaya", "gayi", "gai",
              "हो", "होने", "होता", "होती", "जाए", "जाये", "जाता", "जाती", "जाने", "गया", "गई")
GIVE_AUX = S("do", "de", "dein", "den", "dena", "dijiye", "दो", "दें", "दे", "दीजिए", "देना")

# "without" / "bina" are not negators: "fry without burning" still says fry.
NEG_WORDS = S("mat", "nahi", "nahin", "nai", "nhi", "mana", "not", "never", "dont",
              "doesnt", "didnt", "cant", "cannot", "shouldnt", "mustnt", "wont", "avoid",
              "no", "मत", "नहीं", "नही", "मना")
FORGET = S("bhool", "bhoolna", "bhulna", "bhooliye", "bhoolen", "bhoolo", "forget",
           "भूलना", "भूलें", "भूलिए", "भूलो")
NA_WORDS = S("na", "ना", "न")
NAHI = S("nahi", "nahin", "नहीं", "नही")
TO = S("to", "toh", "तो")
STOP = S("stop", "rok", "roko", "rokna", "rokiye", "रोको", "रोकना", "रोक")
OFF = S("band", "bujha", "bujhao", "off", "बंद", "बुझा", "बुझाओ", "ऑफ")
OFF_EN = S("turn", "switch")
HEAT_DEVICE = S("gas", "chulha", "stove", "burner", "flame", "anch", "aanch",
                "गैस", "चूल्हा", "आंच", "बर्नर")
HEAT_CONTEXT = HEAT_DEVICE | S("seeti", "siti", "whistle", "सीटी")
MIXER = S("mixer", "blender", "grinder", "मिक्सर")
TEMPER = S("tadka", "tarka", "chaunk", "chhaunk", "baghar", "तडका", "छौंक")
FLAME_LEVEL = S("kam", "jyada", "jada", "tej", "dhimi", "dhima", "medium", "low", "high",
                "halki", "halka", "कम", "ज्यादा", "तेज", "धीमी", "धीमा", "हल्की", "हल्का")

LENTILS = S("moong", "mung", "masoor", "masur", "chana", "toor", "tur", "arhar", "urad",
            "panchmel", "dhuli", "chilka", "sabut", "makhani", "tadka")
LENTIL_NEXT = S("ko", "ka", "ki", "mein", "me", "main", "makhani", "tadka", "tarka", "chawal",
                "chaval", "fry", "aur", "pak", "gal", "bhigo", "dho", "soup", "bhi", "ab")
LENTIL_KE_NEXT = S("saath", "sath", "liye", "upar", "andar", "jaisa", "jaise", "pani")

COND_HI = S("jab", "agar", "yadi", "जब", "अगर", "यदि")
COND_EN = S("if", "when", "once", "unless", "until", "till", "before", "after")
COND_TERM = S("to", "toh", "tab", "then", "तो", "तब")
COND_END = S("jata", "jati", "jate", "jaye", "jae", "jaen", "jaega", "jayega", "ho", "hota",
             "hoti", "hote", "hojaye", "hojae", "lage", "lagta", "lagti", "aye", "aa", "dikhe",
             "hai", "hain", "जाए", "जाये", "जाता", "जाती", "जाते", "हो", "होता", "होती",
             "लगे", "लगता", "आए", "आये", "आ", "दिखे", "है", "हैं")
TAK = S("tak", "तक")
ASIDE = S("taki", "varna", "otherwise", "because", "kyunki", "kyonki", "ताकि", "वरना",
          "क्योंकि")
SO_NEXT = S("that", "it", "its", "the", "they")
OR_NEXT = S("it", "else", "the", "they")

VAGUE = S("thoda", "thodi", "thode", "jara", "jyada", "jada", "kam", "itna", "itni", "itne",
          "utna", "utni", "jitna", "jitni", "kuch", "kafi", "andaja", "andaje", "andaj",
          "lagbhag", "takriban", "svadanusar", "jarurat", "some", "few", "plenty",
          "halka", "halki", "halke", "हल्का", "हल्की", "हल्के",
          "थोडा", "थोडी", "थोडे", "जरा", "ज्यादा", "कम", "इतना", "इतनी", "इतने", "उतना",
          "जितना", "कुछ", "काफी", "अंदाज", "अंदाजे", "अंदाजा", "अंदाज़", "लगभग",
          "स्वादानुसार", "जरूरत")
ABOUT = S("about", "around", "approximately", "roughly", "approx", "karib", "करीब")
DEICTIC = S("aisa", "aisi", "aise", "vaisa", "vaisi", "ऐसा", "ऐसी", "ऐसे")
DEICTIC_TARGET = S("colour", "color", "rang", "texture", "consistency", "ho", "hone", "dikhe",
                   "dikhne", "lage", "ban", "रंग", "कलर", "हो", "होने", "दिखे", "दिखने")
SA = S("sa", "si", "se", "सा", "सी", "से")
TIME = S("der", "time", "samay", "minute", "minutes", "min", "mins", "second", "seconds", "sec",
         "ghanta", "ghante", "hour", "hours", "hr", "hrs", "din", "day", "days", "rat", "baar",
         "times", "seeti", "siti", "whistle", "whistles", "degree", "degrees", "while",
         "मिनट", "सेकंड", "घंटा", "घंटे", "बार", "सीटी", "दिन", "देर", "रात", "समय")
TASTE = S("svad", "swad", "taste", "स्वाद")
ACCORDING = S("anusar", "according", "per", "अनुसार")

UNITS = S("cup", "cups", "katori", "katoriyan", "bowl", "bowls", "chammach", "chamach",
          "chamcha", "spoon", "spoons", "spoonful", "spoonfuls", "tablespoon", "tablespoons",
          "tbsp", "tbs", "teaspoon", "teaspoons", "tsp", "gram", "grams", "gm", "gms", "g",
          "kg", "kilo", "kilos", "ml", "litre", "liter", "litres", "liters", "glass", "glasses",
          "gilas", "pinch", "pinches", "chutki", "mutthi", "handful", "pao", "packet", "dash",
          "drop", "drops", "bund", "inch", "inches", "piece", "pieces", "tukda", "tukde",
          "clove", "cloves", "ladle", "karchi", "kadchi", "mug", "ser",
          "कप", "कटोरी", "चम्मच", "चमच", "ग्राम", "किलो", "लीटर", "मिली", "गिलास", "चुटकी",
          "मुट्ठी", "पाव", "कलछी", "इंच", "टुकडा", "टुकडे", "बूंद", "पैकेट")
COUNTABLE = S("onion", "onions", "tomato", "tomatoes", "potato", "potatoes", "egg", "eggs",
              "carrot", "carrots", "chilli", "chillies", "chili", "chilies", "lemon", "lemons",
              "cardamom", "cardamoms", "cardamom pods", "pyaj", "pyaz", "tamatar", "alu",
              "anda", "ande", "gajar", "nimbu", "mirch", "mirchi", "mirchiyan", "elaichi",
              "ilaichi", "laung", "lehsun", "patta", "patte", "kali",
              "प्याज", "टमाटर", "आलू", "अंडा", "अंडे", "गाजर", "मिर्च", "मिर्चें", "इलायची",
              "लौंग", "नींबू", "कली", "पत्ते",
              # Nuts are counted ("8-10 kaju").
              "kaju", "badam", "kishmish", "akhrot", "pista", "khajur", "cashew", "cashews",
              "almond", "almonds", "raisin", "raisins", "walnut", "walnuts", "pistachio",
              "pistachios", "काजू", "बादाम", "किशमिश", "अखरोट", "पिस्ता", "खजूर")
BHAR = S("bhar", "भर")
ARTICLE = S("a", "an")
NUMBERS = {**{skel(k): v for k, v in {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "half": .5, "quarter": .25, "couple": 2,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "panch": 5, "paanch": 5, "chhe": 6,
    "saat": 7, "aath": 8, "nau": 9, "das": 10, "aadha": .5, "aadhi": .5, "aadhe": .5,
    "pauna": .75, "paune": .75, "sava": 1.25, "dedh": 1.5, "derh": 1.5, "dhai": 2.5}.items()},
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "छह": 6, "सात": 7, "आठ": 8, "नौ": 9,
    "दस": 10, "आधा": .5, "आधी": .5, "आधे": .5, "डेढ": 1.5, "ढाई": 2.5, "सवा": 1.25,
    "पौना": .75, "पौने": .75, "½": .5, "¼": .25, "¾": .75, "⅓": 1 / 3, "⅔": 2 / 3}
# Larger counts and weights ("das se barah kaju", "dhai sau gram"). Romanised
# "bara" is left out: it usually means big ("bara chammach").
NUMBERS.update({skel(k): v for k, v in {
    "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "fifty": 50,
    "hundred": 100, "gyarah": 11, "barah": 12, "pandrah": 15, "bees": 20, "pachchis": 25,
    "tees": 30, "chalis": 40, "pachas": 50, "sau": 100}.items()})
NUMBERS.update({normalise(k): v for k, v in {
    "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14, "पंद्रह": 15, "सोलह": 16, "सत्रह": 17,
    "अठारह": 18, "उन्नीस": 19, "बीस": 20, "पच्चीस": 25, "तीस": 30, "चालीस": 40, "पचास": 50,
    "सौ": 100}.items()})
# "do sau" is 200, not a range from two to a hundred.
MULTIPLIER = S("sau", "hundred", "thousand", "hajar", "सौ", "हजार")
RANGE_SEP = S("-", "\u2013", "se", "ya", "or", "to", "से", "या")

STEP_OPEN = P("ab", "fir", "uske bad", "iske bad", "sabse pehle", "pehle", "first", "then",
              "next", "now", "after that", "finally", "akhir mein", "chaliye", "chalo", "okay",
              "ok", "अब", "फिर", "उसके बाद", "इसके बाद", "पहले", "सबसे पहले", "चलिए")
LEAD_FILLER = S("aur", "and", "to", "toh", "so", "और", "तो")
OPENER_WORDS = frozenset(p[0] for p in STEP_OPEN if len(p) == 1)
CONTINUE = P("tab", "to", "toh", "tak", "aur", "and", "or", "ya", "varna", "nahi to", "taki",
             "so that", "until", "till", "jab tak", "otherwise", "bhi", "तब", "तो", "तक", "और",
             "या", "वरना", "नहीं तो", "ताकि", "जब तक")
OPEN_END = S("ko", "ka", "ki", "ke", "mein", "me", "se", "aur", "ya", "par", "pe", "jab", "agar",
             "tak", "the", "a", "an", "of", "and", "or", "with", "in", "into", "until", "till",
             "if", "when", "isme", "usme", "to", "toh", "tab",
             "को", "का", "की", "के", "में", "से", "और", "या", "पर", "जब", "अगर", "इसमें", "तो", "तब")

# Hindi verb stems: (action, stems, kind).
#   c      consonant-final stem: daal-o, daal-na, daal-iye, daal-te, daal-kar
#   a      vowel-final causative stem: mila-o, mila-iye, mila-te, mila-kar
#   state  takes ho / jaye as well as do / lo ("sukh jaye")
#   light  noun or adjective that needs karo / ho ("garam karo", "gaadha hone do")
_ROMAN = [
    ("add", ["daal", "chhidak"], "c"),
    ("mix", ["mila", "chala", "hila", "ghuma"], "a"),
    ("mix", ["phent"], "c"),
    ("mix", ["mix"], "light"),
    ("pour", ["udel", "undel"], "c"),
    ("knead", ["goondh", "gooth"], "c"),
    ("roll", ["bel"], "c"),
    ("chop", ["kaat", "katar"], "c"),
    ("chop", ["kaddukas"], "light"),
    ("heat", ["paka", "jala", "garma"], "a"),
    ("heat", ["pak", "bhoon", "bhun", "tal", "sek", "senk", "ubaal", "chhaunk", "bhuj", "jal"], "c"),
    ("heat", ["garam", "garm", "naram", "dheema", "dheemi", "tez", "on"], "light"),
    ("reduce", ["sukha"], "a"),
    ("reduce", ["sookh"], "state"),
    ("reduce", ["gaadha"], "light"),
    ("other", ["laga", "saja", "bhigo"], "a"),
    ("other", ["dho", "chhaan", "dhak", "nikaal", "rakh", "chheel", "pees", "paros", "masal",
               "nichod", "ruk"], "c"),
    ("other", ["thanda", "intezaar"], "light"),
]
_DEV = [
    ("add", ["डाल", "छिडक"], "c"),
    ("mix", ["मिला", "चला", "हिला"], "a"),
    ("mix", ["फेंट"], "c"),
    ("mix", ["मिक्स", "मैश", "ब्लेंड"], "light"),
    ("add", ["ऐड", "एड"], "light"),
    ("other", ["ग्राइंड", "स्टफ"], "light"),
    ("pour", ["उडेल"], "c"),
    ("knead", ["गूंथ", "गुंथ", "गूंध", "गुंध"], "c"),
    ("roll", ["बेल"], "c"),
    ("chop", ["काट", "कतर"], "c"),
    ("chop", ["कद्दूकस"], "light"),
    ("heat", ["पका", "जला"], "a"),
    ("heat", ["पक", "भून", "भुन", "तल", "सेंक", "सेक", "उबाल", "जल"], "c"),
    ("heat", ["गरम", "गर्म", "नरम", "धीमा", "धीमी", "तेज", "फ्राई", "रोस्ट", "सॉते"], "light"),
    ("reduce", ["सुखा"], "a"),
    ("reduce", ["सूख"], "state"),
    ("reduce", ["गाढा"], "light"),
    ("other", ["लगा", "सजा", "भिगो"], "a"),
    ("other", ["धो", "छान", "ढक", "निकाल", "रख", "छील", "पीस", "परोस", "रुक"], "c"),
    ("other", ["ठंडा"], "light"),
]
# Ending -> rank: 0 imperative or finite, 1 participle or past, 2 conjunctive.
# "ne" and "te" depend on the next word (pakne do / pakne ke baad; chalate raho / chalate hue).
_END_ROMAN_C = {"o": 0, "iye": 0, "ie": 0, "iyega": 0, "en": 0, "ein": 0, "na": 0, "ni": 0,
                "ne": "ne", "te": "te", "ti": "te", "ta": 1, "a": 1, "i": 1, "e": 1,
                "enge": 0, "ege": 0, "unga": 0, "ungi": 0, "oge": 0,
                "kar": 2, "ke": 2, "kr": 2, "do": 0, "de": 0, "dena": 0, "dijiye": 0, "lo": 0,
                "le": 0, "lena": 0, "lijiye": 0}
_END_ROMAN_A = {"o": 0, "iye": 0, "ie": 0, "en": 0, "ein": 0, "yen": 0, "yein": 0, "na": 0,
                "ni": 0, "ne": "ne", "te": "te", "ti": "te", "ya": 1, "yi": 1, "ye": 1,
                "enge": 0, "yenge": 0, "unga": 0, "oge": 0,
                "kar": 2, "ke": 2, "do": 0, "de": 0, "dena": 0, "lo": 0, "le": 0}
_END_DEV_C = {"ो": 0, "ें": 0, "िए": 0, "िये": 0, "िएगा": 0, "ना": 0, "नी": 0, "ने": "ne",
              "ते": "te", "ती": "te", "ता": 1, "ा": 1, "ी": 1, "े": 1, "कर": 2, "के": 2,
              "ेंगे": 0, "ूंगा": 0, "ोगे": 0}
_END_DEV_A = {"ओ": 0, "एं": 0, "एँ": 0, "इए": 0, "इये": 0, "ना": 0, "नी": 0, "ने": "ne",
              "ते": "te", "ती": "te", "या": 1, "ई": 1, "ए": 1, "कर": 2, "के": 2,
              "एंगे": 0, "ऊंगा": 0, "ओगे": 0}
# Forms that collide with common non-verbs after spelling folding.
_NOT_VERBS = S("masala", "masale", "chana", "chane", "chani", "tali", "kali", "bela", "pakka",
               "rakhi", "dale", "sukha", "bhuna", "kata", "kati", "tala", "chalo", "chalte",
               "mile", "milo", "chala", "laga", "lagi", "lage", "pake", "sake", "seke",
               "belan", "बेलन", "चलो", "मिले")

_EN = {
    "add": ["add", "put", "sprinkle", "throw", "drop in"],
    "mix": ["mix", "stir", "combine", "whisk", "beat", "fold", "blend", "toss"],
    "pour": ["pour", "drizzle"],
    "knead": ["knead"],
    "roll": ["roll"],
    "chop": ["chop", "cut", "slice", "dice", "mince", "grate", "shred"],
    "heat": ["heat", "cook", "fry", "saute", "roast", "toast", "boil", "simmer", "bake",
             "temper", "sear", "grill", "warm"],
    "reduce": ["reduce", "thicken", "evaporate"],
    "other": ["wash", "rinse", "soak", "drain", "strain", "peel", "cover", "serve", "garnish",
              "rest", "cool", "remove", "transfer", "grind", "mash", "squeeze", "wait"],
}


def _build_english():
    table = {}
    for action, verbs in _EN.items():
        for b in verbs:
            if " " in b:
                continue
            stem = b[:-1] if b.endswith("e") else b
            for f, rank in ((b, 0), (b + "s", 0), (b + "es", 0), (stem + "ing", 0),
                            (b + "ing", 0), (stem + "ed", 1), (b + "ed", 1)):
                table.setdefault(skel(f), (action, rank))
            if b.endswith("y"):
                table.setdefault(skel(b[:-1] + "ies"), (action, 0))
                table.setdefault(skel(b[:-1] + "ied"), (action, 1))
    for f in ("dries", "drying"):
        table[skel(f)] = ("reduce", 0)
    for f in ("dried",):
        table[skel(f)] = ("reduce", 1)
    return table


def _build_hindi():
    forms, bare = {}, {}
    for stems, end_c, end_a in ((_ROMAN, _END_ROMAN_C, _END_ROMAN_A), (_DEV, _END_DEV_C, _END_DEV_A)):
        for action, words, kind in stems:
            for w in words:
                stem = skel(normalise(w))
                bare[stem] = (action, kind)
                endings = end_c if kind in ("c", "state") else end_a if kind == "a" else {}
                for end, rank in endings.items():
                    raw = normalise(w) + end
                    form = skel(raw)
                    if form not in _NOT_VERBS:
                        forms.setdefault(form, (action, rank, stem))
    return forms, bare


EN_FORMS = _build_english()
HI_FORMS, HI_BARE = _build_hindi()


# ------------------------------------------------------------------ analysis

@dataclass
class _Clause:
    toks: list
    role: list          # "main", "cond" or "aside" per token
    until: list         # True where the condition is an until-condition


@dataclass
class Analysis:
    action: str | None
    vague: bool
    negated: bool
    measurement: bool
    main_verb: str | None    # first main-clause verb action, if any
    any_verb: bool
    cond_only: bool          # a condition with no main clause yet
    toks: list


def _nxt(toks, i, k=1):
    return toks[i + k] if i + k < len(toks) else None


def _prv(toks, i, k=1):
    return toks[i - k] if i - k >= 0 else None


def _starts(toks, phrases, i=0):
    return any(tuple(toks[i:i + len(p)]) == p for p in phrases)


def _is_number_do(toks, i):
    """'do' followed by a unit, ingredient or number is the number two."""
    n = _nxt(toks, i)
    return n is not None and (n in UNITS or n in COUNTABLE or _number(n) is not None)


def _aux_after(toks, i):
    """Auxiliary completing the stem at i, allowing one negator in between
    ("sukh nahi jaata", "band mat karna")."""
    for j in (i + 1, i + 2):
        if j >= len(toks):
            return None
        t = toks[j]
        if t in ACTION_AUX or t in LIGHT_AUX or t in STATE_AUX or t in CONJ_AUX:
            if t in S("do", "दो") and _is_number_do(toks, j):
                return None
            return t
        if j == i + 1 and (t in NEG_WORDS or t in NA_WORDS):
            continue
        return None
    return None


def _is_lentil(toks, i):
    p, n = _prv(toks, i), _nxt(toks, i)
    if p in LENTILS or n in LENTIL_NEXT:
        return True
    return n in CONJ_AUX and _nxt(toks, i, 2) in LENTIL_KE_NEXT


def _verb(toks, i):
    """(action, rank) when token i is a kitchen verb, else None."""
    t, n = toks[i], _nxt(toks, i)
    hit = None
    if t in HI_FORMS:
        action, rank, stem = HI_FORMS[t]
        if rank == "ne":
            rank = 0 if n in GIVE_AUX else 2
        elif rank == "te":
            rank = 2 if n in S("hue", "huye", "हुए") else 0
        hit = (action, rank, stem)
    elif t in HI_BARE:
        action, kind = HI_BARE[t]
        aux = _aux_after(toks, i)
        if aux is not None:
            ok = {"light": LIGHT_AUX | STATE_AUX, "state": ACTION_AUX | STATE_AUX | CONJ_AUX,
                  "c": ACTION_AUX | CONJ_AUX, "a": ACTION_AUX | CONJ_AUX}[kind]
            if kind == "light":
                ok = ok | (ACTION_AUX if t in S("on") else frozenset())
            if aux in ok:
                rank = 2 if aux in CONJ_AUX and aux not in LIGHT_AUX - CONJ_AUX else 0
                if kind == "light" and aux in CONJ_AUX:
                    rank = 0 if _nxt(toks, i, 2) in ACTION_AUX else 2
                hit = (action, rank, t)
    if hit:
        action, rank, stem = hit
        if t == skel("daal") and _is_lentil(toks, i):     # only the bare word "dal"
            return None
        if stem in S("chala", "चला", "jala", "जला", "on"):
            before = set(toks[max(0, i - 3):i])
            if before & HEAT_DEVICE and stem in S("chala", "चला") and \
                    _prv(toks, i) not in S("par", "pe", "पर"):
                action = "heat"            # "gas chala do"
            elif before & MIXER:
                action = "mix"             # "mixer chala do"
        if stem in S("laga", "लगा"):
            action = "heat" if set(toks[max(0, i - 3):i]) & TEMPER else "other"
        return action, rank
    if t in EN_FORMS:
        action, rank = EN_FORMS[t]
        if t == "mix" and n == "of":
            return None
        if t in S("put", "throw") and n in S("aside", "away", "lid", "on"):
            action = "other"
        return action, rank
    if t in S("dry") and n in S("up", "out"):
        return "reduce", 0
    if t in S("kam", "कम", "jyada", "ज्यादा") and _aux_after(toks, i) in LIGHT_AUX:
        return ("heat", 0) if set(toks[max(0, i - 3):i]) & HEAT_DEVICE else ("other", 0)
    return None


def _verbish(toks, i):
    t = toks[i]
    return (_verb(toks, i) is not None or t in ACTION_AUX or t in LIGHT_AUX
            or t in STATE_AUX or t in HI_BARE or t in OFF or t in STOP)


def _is_negator(toks, i):
    t, n = toks[i], _nxt(toks, i)
    if t in NAHI and n in TO:
        return False                       # "nahi to" = otherwise
    if t == "no":
        return n is not None and n not in S("longer", "more", "matter")
    if t in NEG_WORDS:
        return True
    if t in NA_WORDS:
        return n is not None and _verbish(toks, i + 1)   # "na daalein"; not emphatic "daalo na"
    return False


SEQUENCE_HI = P("se pehle", "se pahle", "ke baad", "से पहले", "के बाद")


def _roles(toks):
    """Mark each token of one clause as main, cond (condition) or aside."""
    n = len(toks)
    role, until = ["main"] * n, [False] * n

    def mark(lo, hi, is_until):
        for k in range(lo, hi):
            role[k], until[k] = "cond", is_until

    verbs = [i for i in range(n) if _verb(toks, i)]
    i = 0
    # A leading infinitive sets the timing of the instruction that follows.
    # Don't absorb earlier independent verbs or negative instructions.
    if verbs:
        v = verbs[0]
        if (toks[v].endswith(("ne", "ने")) and _starts(toks, SEQUENCE_HI, v + 1)
                and not any(_is_negator(toks, k) or toks[k] in OFF | STOP for k in range(v))):
            i = v + 3
            mark(0, i, False)
    while i < n:
        t, nx = toks[i], _nxt(toks, i)
        if t in COND_HI:
            jab_tak = nx in TAK
            j, end = i + (2 if jab_tak else 1), n
            while j < n:
                if toks[j] in COND_TERM:
                    end = j
                    break
                if toks[j] in COND_END and j > i + 1:
                    while j + 1 < n and toks[j + 1] in COND_END | STATE_AUX:
                        j += 1
                    end = j + 1
                    break
                j += 1
            mark(i, end, jab_tak)
            i = end
            continue
        if t in COND_EN and t.isascii():
            later = [v for v in verbs if v > i]
            leading = all(role[k] != "main" or toks[k] in LEAD_FILLER | OPENER_WORDS
                          for k in range(i))
            if leading and "then" in toks[i:]:
                end = toks.index("then", i)
            elif leading and len(later) >= 2:
                end = later[-1]
            else:
                end = n
            mark(i, end, t in S("until", "till", "before"))
            i = end
            continue
        if t in TAK and i > 0 and role[i - 1] == "main":
            k = i
            while k > 0 and role[k - 1] == "main":
                p = toks[k - 1]
                v = _verb(toks, k - 1)
                # Stop at the main clause's verb; a stem completed by "hone"
                # ("gaadha hone tak") belongs to the condition.
                if p in ACTION_AUX or p in LIGHT_AUX or \
                        (v and v[1] == 0 and p not in STATE_AUX
                         and _aux_after(toks, k - 1) not in STATE_AUX):
                    break
                k -= 1
            mark(k, i + 1, True)       # "ubaal aane tak", "golden brown hone tak"
        if t in COND_TERM and _prv(toks, i) in COND_END and role[i - 1] == "main":
            k = i
            while k > 0 and role[k - 1] == "main":
                k -= 1
            mark(k, i, False)          # "tel garam ho jaye to ..."
        aside = (t in ASIDE or (t == "so" and nx in SO_NEXT) or (t == "or" and nx in OR_NEXT)
                 or (t in NAHI and nx in TO))
        if aside and i > 0:
            for k in range(i, n):
                if role[k] == "main":
                    role[k] = "aside"
            break
        i += 1
    return role, until


def _clauses(toks):
    out, cur = [], []
    for t in toks:
        if t in BOUNDARY:
            if cur:
                out.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        out.append(cur)
    return out


def analyse(text: str) -> Analysis:
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    # Hindi ASR can hear डाल देंगे as दाल देंगे. Require an explicit
    # object before the verb and keep the original transcript as evidence.
    text = re.sub(r"(^|\s)(चीनी|नमक|पानी|दूध|तेल|घी)\s+दाल(?=\s+देंगे(?:\s|$|[।,.]))",
                  r"\1\2 डाल", text)
    toks = tokens(text)
    action = main_verb = None
    negated = any_verb = False
    cond_only = False
    for clause in _clauses(toks):
        role, until = _roles(clause)
        main = [(r[1], i, r[0]) for i in range(len(clause))
                if role[i] == "main" and (r := _verb(clause, i))]
        cond = [(r[1], i, r[0]) for i in range(len(clause))
                if role[i] == "cond" and (r := _verb(clause, i))]
        any_verb = any_verb or bool(main or cond)
        neg = [i for i in range(len(clause)) if _is_negator(clause, i)]
        main_neg = [i for i in neg if role[i] == "main"]
        cond_neg = [i for i in neg if role[i] == "cond" and not until[i]]
        stops = [i for i in range(len(clause)) if role[i] == "main" and (
            clause[i] in STOP
            or (clause[i] in OFF and (_aux_after(clause, i) in LIGHT_AUX | ACTION_AUX
                                      or clause[i] in S("bujha", "bujhao", "बुझा", "बुझाओ")))
            or (clause[i] in OFF_EN and skel("off") in clause[i + 1:i + 4]))]
        # "mat bhoolna" / "don't forget" cancels its negator: a reminder to do it.
        forgets = [i for i in range(len(clause)) if role[i] == "main" and clause[i] in FORGET]
        if forgets and main_neg:
            main_neg = main_neg[:-1] if len(main_neg) <= len(forgets) else main_neg
        if main_neg and stops:
            clause_neg = len(main_neg) % 2 == 0   # "don't stop stirring" = keep stirring
        else:
            clause_neg = bool(main_neg or stops)
        if cond_neg and not main:
            clause_neg = True                  # cannot tell what is negated: say so
        negated = negated or clause_neg
        if main and main_verb is None:
            main_verb = min(main)[2]
        if action is None:
            if main:
                action = min(main)[2]
            elif stops:
                action = "heat" if set(clause) & HEAT_CONTEXT else \
                    "mix" if set(clause) & MIXER else "other"
            elif all(r == "main" for r in role) and set(clause) & HEAT_DEVICE and \
                    set(clause) & (FLAME_LEVEL | S("keep", "rakho", "rakhe", "rakhiye")):
                action = "heat"            # verbless flame setting: "keep the flame low"
        if "cond" in role and not main and not stops and \
                all(r != "main" or clause[k] in COND_TERM | TAK for k, r in enumerate(role)):
            cond_only = True
        elif main or stops:
            cond_only = False
    if action is None:
        for clause in _clauses(toks):
            role, _ = _roles(clause)
            cond = [(r[1], i, r[0]) for i in range(len(clause))
                    if role[i] == "cond" and (r := _verb(clause, i))]
            if cond:
                action = min(cond)[2]
                break
    return Analysis(action, _vague(toks), negated, _measurement(toks), main_verb, any_verb,
                    cond_only, toks)


def _number(t):
    if t is None:
        return None
    if t in NUMBERS:
        return NUMBERS[t]
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", t):
        return float(t)
    if re.fullmatch(r"[0-9]+/[0-9]+", t):
        a, b = t.split("/")
        return int(a) / int(b) if int(b) else None
    return None


def _unit_after(toks, i, span=3):
    """True if a unit or countable item follows i within `span` tokens,
    skipping numbers, range words, articles and one adjective."""
    skipped = 0
    for j in range(i + 1, min(len(toks), i + 1 + span)):
        t = toks[j]
        if t in TIME or t in BOUNDARY:
            return False
        if t in UNITS or t in COUNTABLE:
            return True
        if _number(t) is not None or t in RANGE_SEP or t in ARTICLE or t == "of":
            continue
        skipped += 1
        if skipped > 1:
            return False
    return False


def _time_after(toks, i, span=3):
    for j in range(i + 1, min(len(toks), i + 1 + span)):
        if toks[j] in TIME:
            return True
        if toks[j] in UNITS or toks[j] in COUNTABLE:
            return False
    return False


def _is_number(toks, i):
    t = toks[i]
    if _number(t) is None:
        return False
    if t in S("do", "दो"):
        p = _prv(toks, i)
        if p is not None and (p in HI_BARE or p in HI_FORMS or p in OFF) and not _is_number_do(toks, i):
            return False
        return _is_number_do(toks, i)
    return True


def _measurement(toks):
    for i, t in enumerate(toks):
        if _is_number(toks, i) and _unit_after(toks, i):
            return True
        if t in ARTICLE and _unit_after(toks, i, span=2):
            return True
        if t in UNITS and _nxt(toks, i) in BHAR:
            return True
    return False


_INGREDIENTS = COUNTABLE | S(
    "dal", "daal", "lentils", "curd", "yogurt", "dahi", "दही", "दाल", "पनीर", "paneer",
    "ghee", "milk", "doodh", "sugar", "cheeni", "salt", "namak", "gud", "gur", "jaggery",
    "oil", "tel", "water", "paani", "rice", "chawal", "flour", "atta", "maida", "butter",
    "besan", "sooji", "suji", "khoya", "mawa", "til", "haldi", "masala", "badam", "kaju",
    "घी", "दूध", "चीनी", "नमक", "गुड़", "तेल", "पानी", "चावल", "आटा", "मैदा", "मक्खन",
    "बेसन", "सूजी", "खोया", "मावा", "तिल", "हल्दी", "मसाला", "बादाम", "काजू",
    "honey", "shahad", "cream", "malai", "turmeric", "jeera", "cumin", "rai", "sarson",
    "mustard", "ajwain", "hing", "dhaniya", "coriander", "adrak", "ginger", "garlic", "saunf",
    "methi", "nariyal", "coconut", "cheese", "makhan", "kesar", "saffron", "dalchini",
    "cinnamon", "imli", "tamarind", "rava", "poha", "vinegar", "sirka", "soda", "cornflour",
    "शहद", "मलाई", "क्रीम", "जीरा", "राई", "सरसों", "अजवाइन", "हींग", "धनिया", "अदरक", "लहसुन",
    "सौंफ", "मेथी", "नारियल", "चीज़", "केसर", "दालचीनी", "इमली", "रवा", "पोहा", "सिरका", "सोडा",
    "बटर", "ऑयल", "शुगर", "मिल्क", "वाटर", "हनी")
# One word allowed between an amount and its ingredient ("lal mirch", "moong dal").
_MODIFIER = LENTILS | S(
    "lal", "hari", "hara", "hare", "kali", "kala", "safed", "sukhi", "sukha", "kasuri",
    "kashmiri", "desi", "fresh", "dry", "red", "green", "black", "white", "chopped", "kati",
    "kata", "kate", "kuti", "pisi", "grated", "sliced", "whole", "bhuna", "bhuni",
    "लाल", "हरी", "हरा", "हरे", "काली", "काला", "सफेद", "सूखी", "सूखा", "कसूरी", "कश्मीरी",
    "देसी", "कटी", "कटा", "कटे", "कुटी", "पिसी", "भुना", "भुनी", "साबुत",
    "मूंग", "मसूर", "चना", "तूर", "अरहर", "उड़द")
# Spoon sizes between the number and the unit ("ek bada chammach").
_SIZE = S("bada", "badi", "bade", "bara", "chhota", "chhoti", "chhote", "bhara", "bhari",
          "level", "heaped", "heaping", "big", "small", "large", "tea", "table",
          "बड़ा", "बड़ी", "बड़े", "छोटा", "छोटी", "छोटे", "भरा", "भरी")
_DAL = S("dal", "दाल")


def amount_fragment(text):
    """A short ingredient phrase can point to an amount without naming an action."""
    words = tokens(text.rstrip(".!। "))
    if words and words[0] in S("bas", "बस", "sirf", "सिर्फ"):
        words = words[1:]
    if len(words) == 3 and words[1] in SA:
        words.pop(1)
    return len(words) == 2 and words[0] in VAGUE and words[1] in _INGREDIENTS


def _verb_dal(words, k):
    """दाल / dal used as the add verb: "ek chammach daal do", ASR "दाल देंगे"."""
    if words[k] not in _DAL:
        return False
    if _verb(words, k):
        return True
    return _nxt(words, k) in ACTION_AUX and _prv(words, k) not in _MODIFIER


def _ingredient_at(words, k):
    """Index of the ingredient named at k, allowing one modifier first."""
    for j in (k, k + 1):
        if j >= len(words):
            return None
        if words[j] in _INGREDIENTS and not _verb_dal(words, j):
            return j
        if words[j] not in _MODIFIER:
            return None
    return None


def named_measurement(text):
    """A clear first amount must not hide a later unnamed measurement.

    The ingredient follows the unit ("do chammach ghee") or, in Hindi word
    order, directly precedes the amount ("cheeni ek cup"). An ingredient
    already named by an earlier amount is never reused for a second one, so
    "do cup doodh ek chammach daalo" stays unresolved.
    """
    words = tokens(text)
    found = False
    claimed = set()
    for i, word in enumerate(words):
        if not (_is_number(words, i) or word in ARTICLE):
            continue
        k = i + 1
        if _nxt(words, i) in _SIZE and _nxt(words, i, 2) in UNITS:
            k += 1                                     # "ek bada chammach"
        unit = words[k] if k < len(words) else None
        if unit in COUNTABLE:
            claimed.add(k)
            found = True
        elif unit in UNITS:
            j = _ingredient_at(words, k + (2 if _nxt(words, k) == "of" else 1))
            if j is not None:
                # "do cup cheeni aur doodh": one amount, two ingredients.
                # A second ingredient with its own amount after it ("doodh,
                # cheeni ek chammach") is a separate item, not a rival.
                m = _ingredient_at(words, j + 2) if _nxt(words, j) in _ALTERNATIVE else None
                if m is not None and not (m + 1 < len(words) and _is_number(words, m + 1)):
                    return False
            else:
                p = i - 1
                while p >= 0 and (_number(words[p]) is not None or words[p] in RANGE_SEP):
                    p -= 1                             # start of "2 se 3", "1 1/2"
                if p < 0 or p in claimed or words[p] not in _INGREDIENTS or _verb_dal(words, p):
                    return False
                if p >= 2 and words[p - 1] in _ALTERNATIVE and words[p - 2] in _INGREDIENTS \
                        and p - 2 not in claimed:
                    return False                       # "doodh aur cheeni do cup"
                j = p
            claimed.add(j)
            found = True
    return found


_ALTERNATIVE = S("aur", "and", "or", "ya", "और", "या") | {","}


def _vague(toks):
    for i, t in enumerate(toks):
        n = _nxt(toks, i)
        if t in VAGUE:
            if n in TIME or (n in SA and _nxt(toks, i, 2) in TIME):
                continue                   # "thodi der", "kuch minute": a duration
            if t in FLAME_LEVEL and (set(toks[max(0, i - 2):i + 3]) & HEAT_DEVICE):
                continue                   # "kam aanch": a flame level
            if t in S("kam", "कम", "jyada", "ज्यादा") and _aux_after(toks, i) in LIGHT_AUX \
                    and set(toks[max(0, i - 3):i]) & HEAT_DEVICE:
                continue
            if t == "some" and n in TIME:
                continue
            return True
        if t in S("bit", "little") and _prv(toks, i) in ARTICLE | S("little"):
            return True                    # "a little", "a bit"
        if t in DEICTIC and n in DEICTIC_TARGET:
            return True                    # "aisa colour", "aisa ho jaaye"
        if t in S("this", "that") and n in S("much", "colour", "color", "texture", "consistency"):
            return True
        if t == "like" and n in S("this", "that"):
            return True
        if t in TASTE and (n in ACCORDING or (n in CONJ_AUX and _nxt(toks, i, 2) in ACCORDING)):
            return True                    # "swaad anusaar", "swaad ke anusaar"
        if t in S("to", "as", "per") and n in S("taste", "needed", "required"):
            return True
        if t in ABOUT and _number(n) is not None:
            return True
    for i in range(len(toks)):
        a = _number(toks[i]) if _is_number(toks, i) or toks[i] not in S("do", "दो") else None
        if a is None:
            continue
        j = i + 1
        if j < len(toks) and toks[j] in MULTIPLIER:
            continue                       # "dhai sau gram" is one amount
        if j < len(toks) and toks[j] in RANGE_SEP:
            j += 1
        b = _number(toks[j]) if j < len(toks) else None
        if b is not None and toks[j + 1:j + 4] == [skel("and"), "a", skel("half")]:
            b += .5                        # "one to one and a half"
            j += 3
        if b is not None and b > a and not _time_after(toks, j):
            return True                    # "ek dedh katori", "2-3 chammach", "do teen"
    return False


def classify(text: str) -> dict:
    """Classify one spoken instruction. See the module docstring."""
    a = analyse(text)
    return {"action": a.action, "vague": a.vague, "negated": a.negated,
            "measurement": a.measurement}


# ----------------------------------------------------------------- grouping

def group_segments(segments: list[dict], *, max_pause: float = 2.0, max_span: float = 25.0,
                   max_segments: int = 6) -> list[list[dict]]:
    """Group consecutive transcript segments that form one instruction.

    Returns the caller's own segment dicts in their original order, each
    exactly once: concatenating the groups gives back the input list. Nothing
    is copied, merged, re-timed or rewritten.

    A new group starts after a pause longer than `max_pause` seconds, when
    the group would exceed `max_segments` or `max_span` seconds, at a step
    opener ("ab", "phir", "then", "uske baad"), and between two complete
    instructions. A segment is joined to the previous group when that group
    ends on an open word ("ko", "aur", "jab tak", "the"), when the group is
    only a condition ("jab tak doodh sukh nahi jaata"), when the new segment
    continues it ("tab", "warna", "until", "mat daalna", "daal do"), or when
    one side has no verb and the group is not closed by punctuation.
    """
    if not isinstance(segments, list):
        raise ValueError("segments must be a list")
    for s in segments:
        if not isinstance(s, dict) or not isinstance(s.get("text"), str):
            raise ValueError("each segment needs a text string")
        for k in ("start", "end"):
            v = s.get(k)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise ValueError("each segment needs finite numeric start and end")
        if s["end"] < s["start"]:
            raise ValueError("segment end is before start")
    groups: list[list[dict]] = []
    state = None
    for seg in segments:
        cur = analyse(seg["text"])
        if groups and _joins(groups[-1], state, seg, cur, max_pause, max_span, max_segments):
            groups[-1].append(seg)
            state = analyse(" ".join(s["text"] for s in groups[-1]))
        else:
            groups.append([seg])
            state = cur
    return groups


def _joins(group, g: Analysis, seg, cur: Analysis, max_pause, max_span, max_segments):
    if seg["start"] - group[-1]["end"] > max_pause:
        return False
    if len(group) >= max_segments or seg["end"] - group[0]["start"] > max_span:
        return False
    if not cur.toks:
        return False
    if not g.toks:
        return False
    gt, ct = g.toks, cur.toks
    closed = gt[-1] in TERMINAL
    lead = 1 if ct[0] in LEAD_FILLER and len(ct) > 1 else 0
    text = " ".join(s["text"] for s in group)
    pending = g.measurement and not named_measurement(text)
    if not closed and (pending or gt[-1] in OPEN_END) and gt[-1] not in _ALTERNATIVE \
            and _separate(g, ct, cur, lead, pending):
        return False                                   # "Add two cups of" + "then stir."
    if not closed and gt[-1] in OPEN_END:
        return True                                    # "isme thoda sa" + "ghee daal do"
    if _starts(ct, STEP_OPEN, lead):
        return False                                   # "ab", "phir", "and then"
    if g.cond_only:
        return True                                    # condition waits for its main clause
    if _starts(ct, CONTINUE) and not closed:
        return True
    if _starts(ct, P("tab", "varna", "nahi to", "taki", "so that", "otherwise", "until", "till",
                     "तब", "वरना", "नहीं तो", "ताकि")):
        return True                                    # cannot start a new instruction
    first = ct[0]
    if (first in NEG_WORDS or first in NA_WORDS or first in ACTION_AUX or first in LIGHT_AUX) \
            and not _is_number_do(ct, 0) and g.main_verb is None:
        return True                                    # "Abhi cheeni" + "mat daalna"
    if g.main_verb is None and cur.main_verb is not None and not closed:
        return True                                    # verbless lead-in + its verb
    if cur.main_verb is None and g.main_verb is not None and g.measurement and not pending \
            and _is_number(ct, lead) and _unit_after(ct, lead):
        return False                                   # a complete addition, then a new amount
    if cur.main_verb is None and not cur.cond_only and not closed:
        return True                                    # verbless tail: "daal do" + "thoda sa"
    return False


CORRECTION = S("no", "nahi", "nahin", "nhi", "sorry", "matlab", "wait", "नहीं", "नही", "मतलब")
OPTIONAL = COND_HI | S("if", "optionally", "optional", "chahe", "chahen", "chaho",
                      "चाहें", "चाहे", "चाहो")


def _separate(g: Analysis, ct, cur: Analysis, lead, pending):
    """The next segment is its own instruction, so it cannot finish the
    group's open phrase or supply the ingredient for its unnamed amount."""
    first = ct[lead]
    if cur.main_verb is not None and _starts(ct, STEP_OPEN, lead):
        return True                                    # "two cups of" + "then stir"
    verb = _verb(ct, lead)
    if (verb and verb[1] == 0 and first.isascii() and first not in HI_BARE
            and first not in HI_FORMS and not first.endswith("ing")
            and _nxt(ct, lead) != "of"):
        return True                                    # English imperative: "stir the pot"
    if not pending:
        return False
    if first in CORRECTION and cur.measurement:
        return True                                    # "do cup" + "nahi, teen cup doodh"
    if first in OPTIONAL and cur.main_verb is not None:
        return True                                    # "do cup" + "agar chahe to doodh daal do"
    return first in NEG_WORDS and cur.main_verb is not None and g.main_verb is not None
