
from agent.conversation import QUESTIONS


def generate_question(field, state, client=None):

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


def generate_response(response, state, client=None):

    # Preserve all permission requests.

    if response.requires_permission:
        return response.message

    # Preserve operational messages.

    if response.action != "ask_question":
        return response.message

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
