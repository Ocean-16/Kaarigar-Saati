"""Exact spoken digit challenges. Identity, expiry storage and attempts belong to the backend."""
import math
import re
import time
import unicodedata

from .resources import get_language_pack
from .schemas import ChallengeResult, ChallengeSpec

_WORDS = {
    "en": ["zero oh", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"],
    "hi": ["शून्य जीरो ज़ीरो", "एक", "दो", "तीन", "चार", "पाँच पांच", "छह छः", "सात", "आठ", "नौ"],
    "as": ["শূন্য শুন্য জিৰো", "এক", "দুই", "তিনি", "চাৰি", "পাঁচ", "ছয় ছয়", "সাত", "আঠ", "ন ন' নয়"],
}
_PREFIXES = {
    "en": ["the code is", "my code is", "code is"],
    "hi": ["मेरा कोड है", "कोड है"],
    "as": ["কোডটো হৈছে"],
}


def _tokens(text):
    clean = unicodedata.normalize("NFC", text.casefold())
    clean = "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in clean)
    return clean.split()


def spoken_digits(text, language):
    """Return exact digits or None. Unknown words, guesses and grouped number words fail."""
    code = get_language_pack(language)["code"]
    if code not in _WORDS:
        return None
    tokens = _tokens(text)
    for prefix in [*_PREFIXES.get(code, []), *_PREFIXES["en"]]:
        start = _tokens(prefix)
        if tokens[:len(start)] == start:
            tokens = tokens[len(start):]
            break
    mapping = {}
    for source in dict.fromkeys([code, "en"]):
        for digit, variants in enumerate(_WORDS[source]):
            for word in variants.split():
                mapping[unicodedata.normalize("NFC", word).strip("'")] = str(digit)
    result = []
    for token in tokens:
        if all(c.isdecimal() for c in token):
            result.extend(str(unicodedata.decimal(c)) for c in token)
        elif token in mapping:
            result.append(mapping[token])
        else:
            return None
    return "".join(result) or None


def validate_challenge(text, challenge, language, *, now=None):
    if not isinstance(challenge, ChallengeSpec):
        raise ValueError("Provide a trusted ChallengeSpec from the backend.")
    if not isinstance(challenge.challenge_id, str) or not 1 <= len(challenge.challenge_id) <= 128 or not isinstance(challenge.digits, str) or not re.fullmatch(r"[0-9]{4,8}", challenge.digits):
        raise ValueError("A challenge needs an ID and 4–8 ASCII digits.")
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
               for v in (challenge.issued_at, challenge.expires_at)):
        raise ValueError("Challenge timestamps must be finite epoch seconds.")
    if challenge.expires_at <= challenge.issued_at:
        raise ValueError("Challenge expiry must follow its issue time.")
    current = time.time() if now is None else now
    if isinstance(current, bool) or not isinstance(current, (int, float)) or not math.isfinite(current):
        raise ValueError("Current time must be finite epoch seconds.")
    if current < challenge.issued_at:
        return ChallengeResult(challenge.challenge_id, "invalid", False, "not_yet_issued")
    if current >= challenge.expires_at:
        return ChallengeResult(challenge.challenge_id, "expired", False, "challenge_expired")
    heard = spoken_digits(text, language)
    if heard is None:
        return ChallengeResult(challenge.challenge_id, "unclear", None, "digits_not_understood")
    match = heard == challenge.digits
    return ChallengeResult(challenge.challenge_id, "matched" if match else "mismatch", match,
                           "exact_digit_match" if match else "different_digits_or_length")
