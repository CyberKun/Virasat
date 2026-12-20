"""Exact food names shared by label matching and the local photo checker.

Do not infer a food from a fuzzy stem or from a Hindi verb ("dal do").
"""
import re

_GROUPS = (
    "lentils dal दाल", "tea chai chaay चाय", "flour atta आटा",
    "paneer पनीर", "potato potatoes aloo aalu आलू", "tomato tomatoes tamatar टमाटर",
    "milk doodh dudh दूध", "water pani paani पानी", "onion onions pyaz pyaaz piyaz pyaj प्याज प्याज़",
    "rice chawal chaawal चावल", "oil tel तेल", "sugar cheeni chini चीनी",
    "carrot carrots gajar गाजर", "salt namak नमक", "ghee ghi घी", "butter makhan मक्खन",
    "cashew cashews kaju काजू", "cream malai क्रीम मलाई", "honey shahad शहद",
    "turmeric haldi हल्दी",
)
ALIASES = {group.split()[0]: frozenset(group.split()) for group in _GROUPS}
_BY_NAME = {word: key for key, names in ALIASES.items() for word in names}
_DAL_AUX = set("do de dein dena diya diye di dijiye ke kar lo le lena liya dete deti denge".split())


def foods(text):
    words = re.findall(r"[\w\u0900-\u0963]+", text.casefold())
    return {_BY_NAME[w] for i, w in enumerate(words) if w in _BY_NAME
            and not (w == "dal" and i + 1 < len(words) and words[i + 1] in _DAL_AUX)}
