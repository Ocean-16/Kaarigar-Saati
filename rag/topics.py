"""Public subjects used to constrain evidence and outbound search queries."""
import re
import unicodedata

TOPICS = {
    "PM Vishwakarma": ("pm vishwakarma", "पीएम विश्वकर्मा", "प्रधानमंत्री विश्वकर्मा",
                       "పీఎం విశ్వకర్మ", "పిఎం విశ్వకర్మ", "పీఎం విశ్వకర్మకు", "ಪಿಎಂ ವಿಶ್ವಕರ್ಮ", "ಪಿ ಎಂ ವಿಶ್ವಕರ್ಮ"),
    "Amazon Karigar": ("amazon karigar", "amazon kaarigar", "अमेज़न कारीगर",
                       "अमेजन कारीगर", "అమెజాన్ కారిగర్", "ಅಮೆಜಾನ್ ಕಾರಿಗರ್"),
    "Development Commissioner Handicrafts": ("handicrafts.nic.in", "development commissioner handicrafts"),
    "Flipkart": ("flipkart", "फ्लिपकार्ट", "ఫ్లిప్‌కార్ట్", "ಫ್ಲಿಪ್‌ಕಾರ್ಟ್"),
    "ONDC": ("ondc", "ओएनडीसी"),
}

SEARCH_FACETS = {
    "requirements": "official eligibility registration requirements and exceptions India",
    "benefits": "official benefits terms and conditions India",
    "process": "official application process and documents India",
    "changes": "official policy changes announcement effective date India",
    "general": "official overview India",
}


def normalize(value):
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(value.split())


def asks_to_apply_without_handloom_mark(text):
    return bool(re.search(
        r"\b(?:can|could|may) (?:i|we) (?:still )?(?:apply|register|join)\b"
        r"(?: (?:for|to) amazon karigar)? without (?:an? )?handloom[- ]mark\b",
        normalize(text),
    ))


def mentioned_topics(text):
    value = normalize(text)
    return [
        topic for topic, aliases in TOPICS.items()
        if any(re.search(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", value) for alias in aliases)
    ]


def public_query(topic, facet):
    """Outbound text is assembled solely from public constants."""
    if topic not in TOPICS or facet not in SEARCH_FACETS:
        return None
    if topic == "ONDC" and facet in ("process", "requirements"):
        return (
            "ONDC seller application seller network "
            "participant small business onboarding"
        )

    return f"{topic} {SEARCH_FACETS[facet]}"


def public_queries(topic, facet):
    """Generate bounded public search alternatives."""

    primary = public_query(topic, facet)

    if not primary:
        return ()

    alternatives = {
        "requirements": "eligibility criteria official FAQ conditions",
        "benefits": "benefits features official scheme guidance",
        "process": "how to join seller onboarding registration official guide",
        "changes": "official notification revised policy effective date",
        "general": "official documentation frequently asked questions",
    }

    secondary = f"{topic} {alternatives[facet]}"

    return tuple(dict.fromkeys((primary, secondary)))
