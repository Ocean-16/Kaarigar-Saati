"""Recognize commands without executing or authorizing commercial actions."""
import unicodedata

from .normalize import normalization_details
from .resources import get_language_pack


def _clean(text):
    text = unicodedata.normalize("NFC", text)
    letters = "".join(char if unicodedata.category(char)[0] in "LMN" else " "
                      for char in text.casefold())
    return " ".join(letters.split())


def _contains(text, phrase):
    return bool(phrase) and f" {phrase} " in f" {text} "


def detect_command(text, language):
    """Return structured intent. The caller must enforce needs_confirmation.

    Bare yes/no replies are not standalone commands; an orchestrator must bind
    them to its pending confirmation and action ID. No confidence is invented.
    """
    pack = get_language_pack(language)
    normalization = normalization_details(text, language)
    normalized = normalization["normalized"]
    clean = _clean(normalized)
    english = get_language_pack("en") if pack.get("accept_english_commands") else {}
    command_phrases = {}
    for source in (english, pack):
        for command, phrases in source.get("commands", {}).items():
            command_phrases.setdefault(command, set()).update(_clean(item) for item in phrases)
    negations = [*pack.get("negations", []), *english.get("negations", [])]
    negated_candidates = {
        command for source in (english, pack)
        for command, phrases in source.get("negated_commands", {}).items()
        if any(_contains(clean, _clean(phrase)) for phrase in phrases)
    }
    has_negation = bool(negated_candidates) or any(_contains(clean, _clean(item)) for item in negations)
    skeleton = " " + clean + " "
    if has_negation:
        for item in sorted((_clean(item) for item in negations), key=len, reverse=True):
            skeleton = skeleton.replace(" " + item + " ", " ")
    skeleton = " ".join(skeleton.split())
    candidates = sorted(negated_candidates | {command for command, phrases in command_phrases.items()
                        if any(_contains(clean, phrase) or (has_negation and _contains(skeleton, phrase))
                               for phrase in phrases)})
    result = {
        "language": pack["code"], "original": text, "normalized": normalized,
        "command": None, "status": "not_command", "candidates": candidates,
        "needs_confirmation": False, "reason": "no_match", "prompt": None,
        "language_review": pack.get("review_status", "unreviewed"),
        "normalization_changes": normalization["changes"],
    }

    def unclear(reason):
        result.update(status="unclear", needs_confirmation=True, reason=reason,
                      prompt=pack.get("prompts", {}).get("unclear_command"))
        return result

    if not clean:
        return unclear("empty")
    if candidates and has_negation:
        return unclear("negated_command")
    if candidates and ("?" in text or "？" in text):
        return unclear("question")
    # Strip only explicitly configured polite words, never arbitrary sentences.
    prefixes = [*pack.get("polite_prefixes", []), *english.get("polite_prefixes", [])]
    suffixes = [*pack.get("polite_suffixes", []), *english.get("polite_suffixes", [])]
    for prefix in sorted((_clean(item) for item in prefixes), key=len, reverse=True):
        if clean.startswith(prefix + " "):
            clean = clean[len(prefix):].strip()
            break
    for suffix in sorted((_clean(item) for item in suffixes), key=len, reverse=True):
        if clean.endswith(" " + suffix):
            clean = clean[:-len(suffix)].strip()
            break
    exact = [command for command, phrases in command_phrases.items() if clean in phrases]
    if len(exact) == 1:
        command = exact[0]
        corrected = bool(normalization["changes"])
        confirmation = command in ("approve", "reject") or corrected
        result.update(command=command, status="matched", reason="normalized_phrase" if corrected else "exact_phrase",
                      candidates=[command],
                      needs_confirmation=confirmation,
                      prompt=pack.get("prompts", {}).get("confirm_" + command) if confirmation else None)
        return result
    if len(candidates) > 1:
        return unclear("multiple_commands")
    if candidates:
        return unclear("extra_context")
    hints = [*pack.get("uncertain_command_words", []), *english.get("uncertain_command_words", [])]
    if any(_contains(clean, _clean(item)) for item in hints):
        return unclear("uncertain_wording")
    uncertain = [command for command, phrases in pack.get("uncertain_commands", {}).items()
                 if clean in {_clean(phrase) for phrase in phrases}]
    if len(uncertain) == 1:
        result["candidates"] = uncertain
        result = unclear("incomplete_phrase")
        if not has_negation and "?" not in text and "？" not in text:
            result["prompt"] = pack.get("prompts", {}).get("confirm_" + uncertain[0], result["prompt"])
        return result
    return result
