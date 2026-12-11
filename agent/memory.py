
from uuid import uuid4
from dataclasses import fields
from shared.schemas import AgentState, ProductData


# Store active conversation sessions
sessions: dict[str, AgentState] = {}


def create_session(language="en"):
    session_id = str(uuid4())

    state = AgentState(
        session_id=session_id,
        language=language
    )

    sessions[session_id] = state
    return state


def get_session(session_id):
    return sessions.get(session_id)


def save_message(state, role, message):
    state.history.append({
        "role": role,
        "message": message
    })


def update_product(state, details, confirmed=False):
    valid_fields = {f.name for f in fields(ProductData)}

    for key, value in details.items():

        if key not in valid_fields or value is None:
            continue

        if getattr(state.product, key) != value:
            setattr(state.product, key, value)

            if key in state.confirmed_fields:
                state.confirmed_fields.remove(key)

            state.listing = None
            state.submission_payload = None
            state.listing_approved = False
            state.submission_approved = False
            state.submission_result = None
            state.pending_action = None
            state.permissions.clear()

            if key == "image_path":
                state.image_approved = False

        if confirmed and key not in state.confirmed_fields:
            state.confirmed_fields.append(key)

    return state


def get_history(state):
    return state.history.copy()


def delete_session(session_id):
    return sessions.pop(session_id, None)
