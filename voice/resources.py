"""Load reusable language resources; model support must be verified separately."""
from copy import deepcopy
from functools import lru_cache
import json
import os
from pathlib import Path
import re


@lru_cache(maxsize=1)
def _registry():
    default = Path(__file__).with_name("languages")
    directory = Path(os.environ.get("KAARIGAR_LANGUAGE_PACKS_DIR", default))
    packs, aliases = {}, {}
    for path in sorted(directory.glob("*.json")):
        pack = json.loads(path.read_text(encoding="utf-8"))
        code = pack["code"]
        if not re.fullmatch(r"[a-z]{2,3}", code) or code in packs:
            raise ValueError(f"Invalid or duplicate language code in {path.name}.")
        packs[code] = pack
        for alias in [code, *pack.get("aliases", [])]:
            alias = alias.strip().casefold()
            if alias in aliases and aliases[alias] != code:
                raise ValueError(f"Conflicting language alias: {alias}.")
            aliases[alias] = code
    if not packs:
        raise ValueError("No language packs found.")
    return packs, aliases


def get_language_pack(language):
    packs, aliases = _registry()
    try:
        code = aliases[language.strip().casefold()]
    except (KeyError, AttributeError):
        raise ValueError("Unsupported language. Choose: " + ", ".join(sorted(packs))) from None
    return deepcopy(packs[code])


def language_codes():
    return tuple(sorted(_registry()[0]))


def get_prompt(name, language):
    """Return a translated prompt, or None; never silently substitute a language."""
    return get_language_pack(language).get("prompts", {}).get(name)
