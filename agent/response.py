
from agent.conversation import QUESTIONS


LOCAL_QUESTIONS = {
    "hi": ("आप कौन-सा उत्पाद बनाते हैं?", "यह किस सामग्री से बना है?",
           "इसके बारे में कुछ और बताएँ।", "एक की कीमत क्या है?",
           "कितने उपलब्ध हैं?", "यह किस श्रेणी का उत्पाद है?"),
    "te": ("మీరు ఏ ఉత్పత్తి తయారు చేస్తారు?", "ఇది ఏ పదార్థంతో తయారైంది?",
           "దీని గురించి మరికొంచెం చెప్పండి.", "ఒక్కోటి ఎంత?",
           "ఎన్ని అందుబాటులో ఉన్నాయి?", "ఇది ఏ వర్గానికి చెందుతుంది?"),
    "kn": ("ನೀವು ಯಾವ ಉತ್ಪನ್ನವನ್ನು ತಯಾರಿಸುತ್ತೀರಿ?", "ಇದು ಯಾವ ವಸ್ತುವಿನಿಂದ ಮಾಡಲಾಗಿದೆ?",
           "ಇದರ ಬಗ್ಗೆ ಇನ್ನಷ್ಟು ತಿಳಿಸಿ.", "ಒಂದರ ಬೆಲೆ ಎಷ್ಟು?",
           "ಎಷ್ಟು ಲಭ್ಯವಿವೆ?", "ಇದು ಯಾವ ವಸ್ತು ವರ್ಗಕ್ಕೆ ಸೇರುತ್ತದೆ?"),
    "hi-en": ("Aap kaunsa product banate hain?", "Yeh kis material se bana hai?",
              "Is product ke baare mein aur bataiye.", "Ek piece ka price kitna hai?",
              "Kitne pieces available hain?", "Yeh kis category ka product hai?"),
    "te-en": ("Meeru ye product tayaaru chestaaru?", "Idi ye material tho tayaarayindi?",
              "Ee product gurinchi inkonchem cheppandi.", "Okko piece price entha?",
              "Enni pieces available unnaayi?", "Idi ye category ki chendutundi?"),
}


def generate_question(field, state, client=None):
    questions = LOCAL_QUESTIONS.get(state.language)
    if questions:
        return questions[list(QUESTIONS).index(field)]

    original_question = QUESTIONS[field]

    product = state.product.name

    if not isinstance(product, str):
        return original_question

    product = product.strip()

    if not product or len(product) > 80:
        return original_question

    if any(char in product for char in "?!\n\r"):
        return original_question

    # Preserve numerical questions until we implement
    # explicit question-field tracking.

    if field in ("price", "quantity"):
        return original_question

    contextual_questions = {
        "material":
            f"What material do you use to make {product}?",

        "description":
            f"What makes your {product} special?",

        "category":
            f"Which craft category does your product, {product}, belong to?"
    }

    return contextual_questions.get(
        field,
        original_question
    )


OPERATION_MESSAGES = {
    "paused": {
        "hi": "काम रुका हुआ है। जारी रखने के लिए «resume» कहें।",
        "te": "పని ఆగింది. కొనసాగించడానికి «resume» అని చెప్పండి.",
        "kn": "ಕೆಲಸ ತಾತ್ಕಾಲಿಕವಾಗಿ ನಿಂತಿದೆ. ಮುಂದುವರಿಸಲು «resume» ಎಂದು ಹೇಳಿ.",
        "hi-en": "Kaam ruk gaya hai. Jaari rakhne ke liye «resume» bolein.",
        "te-en": "Pani aagindi. Continue cheyadaniki «resume» ani cheppandi.",
    },
    "human_escalation": {
        "hi": "इसके लिए किसी व्यक्ति की सहायता चाहिए।",
        "te": "దీనికి ఒక వ్యక్తి సహాయం అవసరం.",
        "kn": "ಇದಕ್ಕೆ ಸಿಬ್ಬಂದಿಯ ಸಹಾಯ ಬೇಕು.",
        "hi-en": "Iske liye kisi insaan ki madad chahiye.",
        "te-en": "Deeniki oka vyakti sahaayam kaavali.",
    },
}


APPROVAL_ACTIONS = (
    "confirm_details", "capture_image", "retake_image", "approve_image",
    "generate_listing", "approve_listing", "submit_listing",
)
LOCAL_APPROVALS = {
    "hi": ("क्या दिखाए गए विवरण और कीमत सही हैं?", "क्या मैं उत्पाद की फ़ोटो लूँ?",
           "क्या मैं दूसरी फ़ोटो लूँ?", "क्या आपको दिखाई गई फ़ोटो मंज़ूर है?",
           "क्या मैं लिस्टिंग का मसौदा बनाऊँ?", "क्या दिखाई गई लिस्टिंग आपको मंज़ूर है?",
           "क्या मैं मंज़ूर लिस्टिंग {marketplace} पर भेजूँ?"),
    "te": ("చూపించిన వివరాలు, ధర సరైనవేనా?", "ఉత్పత్తి ఫోటో తీయనా?",
           "మరో ఫోటో తీయనా?", "చూపించిన ఫోటోను ఆమోదిస్తారా?",
           "లిస్టింగ్ ముసాయిదా తయారు చేయనా?", "చూపించిన లిస్టింగ్‌ను ఆమోదిస్తారా?",
           "ఆమోదించిన లిస్టింగ్‌ను {marketplace}కు పంపనా?"),
    "kn": ("ತೋರಿಸಿದ ವಿವರಗಳು ಮತ್ತು ಬೆಲೆ ಸರಿಯಾಗಿವೆಯೇ?", "ಉತ್ಪನ್ನದ ಫೋಟೋ ತೆಗೆಯಲೇ?",
           "ಇನ್ನೊಂದು ಫೋಟೋ ತೆಗೆಯಲೇ?", "ತೋರಿಸಿದ ಫೋಟೋವನ್ನು ಒಪ್ಪುತ್ತೀರಾ?",
           "ಪಟ್ಟಿಯ ಕರಡು ಸಿದ್ಧಪಡಿಸಲೇ?", "ತೋರಿಸಿದ ಪಟ್ಟಿಯನ್ನು ಒಪ್ಪುತ್ತೀರಾ?",
           "ಒಪ್ಪಿದ ಪಟ್ಟಿಯನ್ನು {marketplace}ಗೆ ಸಲ್ಲಿಸಲೇ?"),
}


FEEDBACK_MESSAGES = {
    "hi": ("प्रतिक्रिया के लिए धन्यवाद।", "बताने के लिए धन्यवाद। मैं क्या बदलूँ?"),
    "te": ("మీ అభిప్రాయానికి ధన్యవాదాలు.", "చెప్పినందుకు ధన్యవాదాలు. నేను ఏమి మార్చాలి?"),
    "kn": ("ಪ್ರತಿಕ್ರಿಯೆಗೆ ಧನ್ಯವಾದಗಳು.", "ತಿಳಿಸಿದ್ದಕ್ಕೆ ಧನ್ಯವಾದಗಳು. ನಾನು ಏನು ಬದಲಾಯಿಸಲಿ?"),
    "hi-en": ("Feedback ke liye shukriya.", "Batane ke liye shukriya. Main kya badloon?"),
    "te-en": ("Feedback ichinanduku dhanyavaadalu.", "Cheppinanduku dhanyavaadalu. Nenu emi maarchali?"),
}


def generate_response(response, state, client=None):

    if response.requires_permission:
        prompts = LOCAL_APPROVALS.get(state.language)
        is_simulated = (response.data.get("simulated") or
                        str(response.data.get("image_path", "")).startswith("mock_images/"))
        if prompts and response.action in APPROVAL_ACTIONS and not is_simulated:
            prompt = prompts[APPROVAL_ACTIONS.index(response.action)].format(
                marketplace=state.marketplace
            )
            return prompt
        return response.message

    if response.action == "feedback" and state.language in FEEDBACK_MESSAGES:
        return FEEDBACK_MESSAGES[state.language][response.data["kind"] == "negative"]

    if response.action != "ask_question":
        return OPERATION_MESSAGES.get(response.action, {}).get(state.language, response.message)

    if not state.missing_fields:
        return response.message

    field = state.missing_fields[0]

    if field not in QUESTIONS:
        return response.message

    return generate_question(
        field,
        state,
        client
    )
