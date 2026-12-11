
from uuid import uuid4
from copy import deepcopy
from dataclasses import asdict

from shared.schemas import AgentResponse


PERMISSION_PROMPTS = {
    "capture_image":
        "May I take a photograph of your product?",

    "retake_image":
        "May I take another photograph?",

    "approve_image":
        "Do you approve this photograph?",

    "generate_listing":
        "May I generate your product listing?",

    "approve_listing":
        "Do you approve this product listing?",

    "submit_listing":
        "May I submit your approved listing?",

    "confirm_details": 
        "Are these product details correct?"
}


# Exact whole-turn responses. A model decision cannot grant permission.
APPROVAL_WORDS = {
    "yes", "approve", "approved", "confirm", "हाँ", "हां", "haan", "han", "ha",
    "అవును", "avunu", "ಹೌದು", "haudu",
}
REJECTION_WORDS = {
    "no", "reject", "cancel", "deny", "नहीं", "nahi", "nahin", "లేదు", "లేదు వద్దు",
    "వద్దు", "ledu", "vaddu", "ಇಲ್ಲ", "ಬೇಡ", "illa", "beda",
}


def explicit_permission(message):
    text = message.strip().casefold().rstrip(".!?।").strip()
    if text in APPROVAL_WORDS:
        return True
    if text in REJECTION_WORDS:
        return False
    return None


def permission_context(state):
    return deepcopy({
        "product": asdict(state.product),
        "listing": state.listing,
        "marketplace": state.marketplace,
        "image_approved": state.image_approved,
        "listing_approved": state.listing_approved,
        "submission_payload": state.submission_payload,
    })


def request_permission(action, state):

    if action not in PERMISSION_PROMPTS:
        raise ValueError("Unknown action")

    if state.pending_action not in (None, action):
        raise ValueError("Another permission is pending")

    state.pending_action = action

    state.permissions[action] = {
        "granted": False,
        "approval_id": str(uuid4()),
        "context": permission_context(state)
    }

    return AgentResponse(
        message=PERMISSION_PROMPTS[action],
        action=action,
        requires_permission=True
    )


def resolve_permission(message, state):

    action = state.pending_action

    if action is None:
        return None

    record = state.permissions.get(action)

    if not record:
        state.pending_action = None
        return None

    if record["context"] != permission_context(state):
        state.permissions.pop(action, None)
        state.pending_action = None
        return None

    choice = explicit_permission(message)

    if choice is True:

        record["granted"] = True
        record["approval_id"] = record.get("approval_id") or str(uuid4())

        state.pending_action = None

        return True

    if choice is False:

        state.permissions.pop(action, None)
        state.pending_action = None

        return False

    return None


def verify_permission(action, state):

    record = state.permissions.get(action)

    if not record or not record["granted"] or not record.get("approval_id"):
        return False

    if record["context"] != permission_context(state):
        return False

    if action == "submit_listing":
        if not (
            state.image_approved
            and state.listing_approved
            and state.listing
            and state.marketplace
        ):
            return False

    return True


def consume_permission(action, state):

    if not verify_permission(action, state):
        raise PermissionError(
            f"Permission denied for {action}"
        )

    record = state.permissions.pop(action)

    return record["approval_id"]
