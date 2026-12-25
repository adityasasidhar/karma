"""Karma's words in other languages.

The English sentence is the key, so the code still reads as what Karma says, and anything not translated yet
comes out in English. The tables are in web/lang/, where the screen reads the same ones.
"""

import functools
import json
from pathlib import Path

TABLES = Path(__file__).parent / "web" / "lang"
# Each language's name, as its own speakers write it.
LANGUAGES = {"en": "English", "hi": "हिन्दी", "bn": "বাংলা", "gu": "ગુજરાતી", "kn": "ಕನ್ನಡ", "ml": "മലയാളം",
             "mr": "मराठी", "or": "ଓଡ଼ିଆ", "pa": "ਪੰਜਾਬੀ", "ta": "தமிழ்", "te": "తెలుగు"}

# The same in English, for telling a model.
NAMES = {"en": "English", "hi": "Hindi", "bn": "Bengali", "gu": "Gujarati", "kn": "Kannada", "ml": "Malayalam",
         "mr": "Marathi", "or": "Odia", "pa": "Punjabi", "ta": "Tamil", "te": "Telugu"}

current = "en"  # one person uses Karma, so one language at a time is enough


def use(code):
    global current
    current = code if code in LANGUAGES else "en"


@functools.cache
def table(code):
    try:
        return json.loads((TABLES / f"{code}.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def t(english, /, **values):
    """The sentence in the chosen language, with its {gaps} filled in."""
    said = table(current).get(english, english) if current != "en" else english
    return said.format(**values) if values else said
