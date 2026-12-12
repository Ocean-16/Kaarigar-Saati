"""Conservative craft spelling normalization with explicit ambiguity reporting."""
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata

from .resources import get_language_pack


@lru_cache(maxsize=1)
def _glossary():
    return json.loads(Path(__file__).with_name("glossary.json").read_text(encoding="utf-8"))


def _phrase_pattern(phrase):
    # Include combining marks in boundaries so Indic syllables stay intact.
    word = r"\w\u0900-\u097f\u0980-\u09ff\u0c00-\u0c7f"
    return re.compile(rf"(?<![{word}])" + re.escape(phrase) + rf"(?![{word}])", re.IGNORECASE)


def normalization_details(text, language):
    if not isinstance(text, str):
        raise ValueError("Text must be a string.")
    code = get_language_pack(language)["code"]
    normalized = re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()
    changes, clarifications = [], []
    glossary = _glossary()
    for entry in glossary["terms"]:
        canonical = entry.get("canonical", {}).get(code)
        if not canonical:
            continue
        for alias in entry.get("safe_aliases", {}).get(code, []):
            pattern = _phrase_pattern(alias)
            if pattern.search(normalized):
                normalized = pattern.sub(lambda match: canonical, normalized)
                changes.append({"term": entry["id"], "from": alias, "to": canonical})
    for entry in glossary.get("ambiguous_hearings", []):
        possible = entry.get("possible_term", {}).get(code)
        known = list(_phrase_pattern(possible).finditer(normalized)) if possible else []
        for phrase in entry.get("heard", {}).get(code, []):
            hits = _phrase_pattern(phrase).finditer(normalized)
            if any(not any(full.start() <= hit.start() and hit.end() <= full.end() for full in known) for hit in hits):
                clarifications.append({
                    "heard": phrase,
                    "possible_term": entry.get("possible_term", {}).get(code),
                    "prompt": entry.get("prompt", {}).get(code),
                })
    return {"original": text, "normalized": normalized,
            "changes": changes, "clarifications": clarifications}


def normalize_text(text, language):
    """Return normalized text; preserve negation, names, numbers, units and meaning."""
    return normalization_details(text, language)["normalized"]
