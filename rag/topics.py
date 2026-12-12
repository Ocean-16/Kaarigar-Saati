"""Public subjects used to constrain evidence and outbound search queries."""
import re
import unicodedata

TOPICS = {
    "PM Vishwakarma": ("pm vishwakarma", "पीएम विश्वकर्मा", "प्रधानमंत्री विश्वकर्मा",
                       "పీఎం విశ్వకర్మ", "పిఎం విశ్వకర్మ", "పీఎం విశ్వకర్మకు", "ಪಿಎಂ ವಿಶ್ವಕರ್ಮ", "ಪಿ ಎಂ ವಿಶ್ವಕರ್ಮ"),
    "Amazon Karigar": ("amazon karigar", "amazon kaarigar", "amazon-karigar", "अमेज़न कारीगर",
                       "अमेजन कारीगर", "అమెజాన్ కారిగర్", "ಅಮೆಜಾನ್ ಕಾರಿಗರ್"),
    "Development Commissioner Handicrafts": ("handicrafts.nic.in", "development commissioner handicrafts"),
    "Flipkart": ("flipkart", "flip kart", "फ्लिपकार्ट", "ఫ్లిప్‌కార్ట్", "ಫ್ಲಿಪ್‌ಕಾರ್ಟ್"),
    "ONDC": ("ondc", "ओएनडीसी"),
}

SEARCH_FACETS = {
    "requirements": "official eligibility registration requirements and exceptions India",
    "benefits": "official benefits terms and conditions India",
    "process": "official application process and documents India",
    "changes": "official policy changes announcement effective date India",
    "general": "official overview India",
}

REGISTRATION_PROCESS = re.compile(
    r"(?:how|where) (?:(?:to|(?:do|can|should) (?:i|we)) )?"
    r"(?:register|sign[- ]?up|apply|join)(?: (?:for|in|on|with|to) (?P<market>.+))?"
)

REGISTRATION_ACTION = r"(?:register(?:ing)?|registration|sign[- ]?up|onboard(?:ing)?|apply(?:ing)?)"
MARKETPLACE_REGISTRATION_FRAGMENTS = (
    ("documents", "en", r"(?:what about (?:the )?|which |what )?"
     r"(?:docs?|documents?|paperwork|papers)(?: (?:(?:are |is )?(?:needed|required)|please))?"),
    ("documents", "en", r"(?:what|which) (?:docs?|documents?|paperwork|papers) "
     r"(?:do (?:i|we) need|should (?:i|we) (?:bring|provide|submit|upload))"),
    ("documents", "en",
     r"(?:(?:what|which) (?:docs?|documents?|papers|paperwork) "
     r"(?:do (?:i|we) need|(?:are|is) (?:needed|required))|what do (?:i|we) need) "
     rf"(?:to|for) {REGISTRATION_ACTION}"),
    ("process", "en", r"(?:seller )?(?:registration|sign[- ]?up|onboarding|application)(?: (?:steps|process|link))?"
     r"|(?:how (?:do|can) (?:i|we) )?(?:get started|start selling)|register|where (?:do|can) (?:i|we) start"),
    ("documents", "te", r"(?:ఏ )?(?:పత్రాలు|డాక్యుమెంట్లు)(?: కావాలి)?"),
    ("process", "te", r"(?:నమోదు|రిజిస్టర్|రిజిస్ట్రేషన్)(?: ఎలా(?: చేయాలి| చేసుకోవాలి)?)?"
     r"|ఎలా (?:నమోదు|రిజిస్టర్)(?: చేయాలి| చేసుకోవాలి)?"),
    ("documents", "te-en", r"(?:(?:em|emi|ye) )?(?:docs?|documents?|papers)(?: (?:kavali|kaavali))"),
    ("process", "te-en", r"(?:(?:ela|ekkada) )?(?:register|registration|sign up|apply)"
     r" (?:ela|ekkada|avvali|cheyali|cheyyali|chesukovali)(?: (?:avvali|cheyali|cheyyali|chesukovali))?"),
)


def normalize(value):
    value = unicodedata.normalize("NFKC", value).casefold()
    value = value.replace("\u200c", "").replace("\u200d", "")
    return " ".join(value.split())


def marketplace_registration_fragment(text):
    """Recognize short onboarding requests, with an optional known marketplace."""
    wording = normalize(text).rstrip(" ?.!").removeprefix("please ")
    market = ""
    for topic in mentioned_topics(wording):
        if topic not in {"Amazon Karigar", "Flipkart"}:
            continue
        for alias in map(normalize, TOPICS[topic]):
            if wording.startswith(alias + " "):
                wording, market = wording[len(alias) + 1:], topic
                break
            if wording.endswith(" " + alias):
                wording = re.sub(r" (?:for|on|in|with)$", "", wording[:-(len(alias) + 1)])
                market = topic
                break
        if market:
            break
    for intent, language, pattern in MARKETPLACE_REGISTRATION_FRAGMENTS:
        if re.fullmatch(pattern, wording):
            return intent, language, market
    return None


def registration_process_target(text):
    """Return the named marketplace, an empty string for an omitted one, or None for other intents."""
    match = REGISTRATION_PROCESS.fullmatch(normalize(text).rstrip(" ?.!"))
    if not match:
        return None
    market = match["market"]
    if not market:
        return ""
    if market in (*TOPICS["Amazon Karigar"], "amazon kari gauri"):
        return "Amazon Karigar"
    if market in TOPICS["Flipkart"]:
        return "Flipkart"
    return None


DOCUMENT_TERMS = re.compile(r"\b(?:docs?|documents?|paperwork|papers)\b|పత్రాల[ుో]|పత్రం|డాక్యుమెంట్")
REGISTRATION_TERMS = re.compile(
    r"\b(?:register\w*|sign[- ]?up|onboard\w*|seller account|apply|application)\b"
    r"|రిజిస్ట్రేషన్|రిజిస్టర్|నమోదు"
)
RECENCY_TERMS = re.compile(
    r"\b(?:latest|recent\w*|chang\w*|updat\w*|new rules|this (?:week|month|year)|as of)\b"
    r"|తాజా|మార్పు|మారాయా|ఇటీవల"
)


def registration_checklist_language(text):
    """Recognize straightforward registration-document questions in the supported languages."""
    value = normalize(text)
    if (not DOCUMENT_TERMS.search(value) or not REGISTRATION_TERMS.search(value)
            or RECENCY_TERMS.search(value)):
        return None
    if re.search(r"[\u0900-\u097f\u0c80-\u0cff]|\b(?:ke liye|chahiye|kaun se|kya)\b", value):
        return None
    if re.search(r"[\u0c00-\u0c7f]", value):
        return "te"
    if re.search(r"\b(?:kavali|kaavali|avvadaniki|cheyadaniki|cheyyadaniki|chesukodaniki|emi|emiti|enti)\b", value):
        return "te-en"
    return "en"


def asks_to_apply_without_handloom_mark(text):
    return bool(re.search(
        r"\b(?:can|could|may) (?:i|we) (?:still )?(?:apply|register|join)\b"
        r"(?: (?:for|to) amazon karigar)? without (?:an? )?handloom[- ]mark\b",
        normalize(text),
    ))


def mentioned_topics(text):
    value = normalize(text)

    def matches(alias):
        pattern = r"(?<!\w)" + re.escape(normalize(alias))
        if re.search(r"[ఀ-౿]", alias):
            pattern += r"(?:లో|కి|కు|పై|ను|తో)?"
        return re.search(pattern + r"(?!\w)", value)

    return [
        topic for topic, aliases in TOPICS.items()
        if any(matches(alias) for alias in aliases)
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
