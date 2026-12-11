
import logging
import math

from copy import deepcopy
from dataclasses import asdict
from uuid import uuid4

from shared.schemas import AgentResponse

from agent.memory import save_message, update_product

from agent.conversation import (
    extract_details,
    find_missing_fields,
    generate_follow_up,
    REQUIRED_FIELDS
)

from agent.permissions import (
    request_permission,
    resolve_permission,
    consume_permission,
    PERMISSION_PROMPTS,
    explicit_permission,
    permission_context
)

from agent.intent import (
    Intent,
    classify_intent,
    normalize_message
)

from agent.planner import build_plan
from agent.response import generate_response
from agent.tools import (
    mock_analyse_image, mock_capture_image, mock_check_image_quality,
    mock_prepare_payload, mock_recommend_price, mock_submit_listing, tools,
)


MARKETPLACES = {
    "amazon": "Amazon Karigar",
    "amazon karigar": "Amazon Karigar",
    "amazon kaarigar": "Amazon Karigar",
    "flipkart": "Flipkart"
}


# Clear existing permissions

def clear_permissions(state):

    state.pending_action = None
    state.permissions.clear()
    state.camera_request = None


# Decide the next action

def decide_next_action(state):

    state.plan = build_plan(state, state.goal)

    return state.plan[0]


# Update state after successful operations

def update_state(state, result):

    action = result["action"]

    if action == "confirm_details":

        state.confirmed_fields = REQUIRED_FIELDS.copy()

    elif action in ("capture_image", "retake_image"):

        update_product(state, {
            "image_path": result["image_path"]
        })

        state.image_approved = False
        state.listing = None
        state.listing_approved = False
        state.submission_payload = None
        state.submission_approved = False

    elif action == "approve_image":

        state.image_approved = True

    elif action == "generate_listing":

        state.listing = deepcopy(result["listing"])
        state.listing_approved = False
        state.submission_payload = None
        state.submission_approved = False

    elif action == "approve_listing":

        state.listing_approved = True

    elif action == "submit_listing":

        state.submission_result = deepcopy(result["result"])
        state.submission_approved = True
        state.stage = "completed"
        state.plan = ["completed"]

    return state


# Prepare information for approval

def prepare_preview(response, action, state):

    if action == "confirm_details":

        product = asdict(state.product)

        summary = ", ".join(
            f"{key}: {product[key]}"
            for key in (*REQUIRED_FIELDS, "dimensions", "handmade")
            if product[key] is not None
        )

        response.message = (
            f"Your product details are: {summary}. "
            "Are these details correct?"
        )

        response.data = deepcopy(product)

    elif action == "approve_image":

        response.data = {"image_path": state.product.image_path}
        if state.product.image_path.startswith("mock_images/"):
            response.message = "This is a simulated photograph. Approve this preview?"
        response.message += f" ({state.product.image_path})"

    elif action == "approve_listing":

        response.data = deepcopy(state.listing)

        response.message = (
            f"Your generated listing is: {state.listing}. "
            "Do you approve it?"
        )

    elif action == "submit_listing":

        response.message = (
            f"May I submit your approved listing "
            f"to {state.marketplace}?"
        )

        response.data = deepcopy(state.submission_payload)
        if response.data.get("simulated"):
            response.message = f"Run a simulated submission to {state.marketplace}?"

    return response


# Calculate the next operation

def authorize_action(action, state, toolset, *, approval_id=None):
    adapters = {
        "capture_image": (toolset.capture_image, mock_capture_image),
        "retake_image": (toolset.capture_image, mock_capture_image),
        "submit_listing": (toolset.submit_listing, mock_submit_listing),
    }
    pair = adapters.get(action)
    real_adapter = pair is not None and pair[0] is not pair[1]
    if real_adapter or toolset.authorize is not None:
        toolset.check_access(action, state.session_id, permission_context(state), approval_id)


def request_camera(state, toolset, action):
    """Return a UI directive. The Android client must request user/OS consent."""
    if toolset.authorize is not None:
        toolset.check_access("request_camera", state.session_id, permission_context(state))
    if not state.camera_request or state.camera_request.get("operation") != action:
        state.camera_request = {
            "request_id": uuid4().hex,
            "operation": action,
            "previous_image_id": state.product.image_path,
        }
    if action == "retake_image":
        # A failed or cancelled replacement must not silently reuse the old photo.
        state.product.image_path = None
        state.image_approved = False
        state.listing = None
        state.listing_approved = False
        state.submission_payload = None
        state.submission_approved = False
    state.stage = action
    return AgentResponse(
        "Open the camera and take a clear product photograph to continue.",
        action="upload_image",
        data={"camera": {
            "action": "open_camera",
            "mode": "retake" if action == "retake_image" else "capture",
            "request_id": state.camera_request["request_id"],
            "user_gesture_required": True,
        }},
    )


def advance(state, toolset):

    state.missing_fields = find_missing_fields(
        state.product
    )

    action = decide_next_action(state)

    if action == "photo_ready":

        return AgentResponse(message="Your photograph is approved.", action="photo_ready")

    state.stage = action

    if (state.camera_request and toolset.capture_image is None
            and action in {"capture_image", "retake_image"}):
        return request_camera(state, toolset, state.camera_request["operation"])

    if action == "human_escalation":

        return AgentResponse(
            message="Human assistance is required.",
            action="human_escalation"
        )

    if action == "completed":

        return AgentResponse(
            message=("Your simulated listing workflow is complete; nothing was published."
                     if state.submission_result.get("simulated") else
                     "Your listing was submitted; live publication has not been verified."),
            action="completed",
            data=deepcopy(state.submission_result)
        )

    if action == "collect_details":

        return AgentResponse(
            message=generate_follow_up(state.product),
            action="ask_question",
            data={
                "requested_field": state.missing_fields[0]
            }
        )

    if action in {"capture_image", "retake_image"} and toolset.capture_image is None:
        return request_camera(state, toolset, action)

    if action == "select_marketplace":

        return AgentResponse(
            message=(
                "Would you like to publish on "
                "Amazon Karigar or Flipkart?"
            ),
            action="select_marketplace"
        )

    if action == "submit_listing":

        if (toolset.prepare_payload is not mock_prepare_payload
                or toolset.submit_listing is not mock_submit_listing):
            toolset.check_access("prepare_listing", state.session_id, permission_context(state))
        state.submission_payload = toolset.prepare_payload(
            deepcopy(state.listing),
            state.marketplace
        )

        if not isinstance(state.submission_payload, dict):
            raise ValueError("Invalid marketplace payload")

        if not state.submission_payload:
            raise ValueError("Empty marketplace payload")

    authorize_action(action, state, toolset)
    response = request_permission(action, state)

    return prepare_preview(response, action, state)


# Request human assistance

def escalate_to_human(state):

    clear_permissions(state)

    state.human_required = True
    state.stage = "human_escalation"
    state.plan = ["human_escalation"]

    return AgentResponse(
        message="Human assistance is required.",
        action="human_escalation"
    )


# Handle failed operations

def handle_error(state, action):

    state.error_count += 1

    clear_permissions(state)

    if action == "submit_listing" or state.error_count >= 3:

        return escalate_to_human(state)

    state.stage = "paused"
    state.plan = []

    return AgentResponse(
        message=(
            "Something went wrong. "
            "Say resume to continue."
        ),
        action="paused"
    )


# Execute authorized operations

def execute_action(action, state, toolset):

    approval_id = consume_permission(action, state)
    authorize_action(action, state, toolset, approval_id=approval_id)

    if action in ("capture_image", "retake_image"):

        for operation, callback, mock in (
            ("check_image_quality", toolset.check_image_quality, mock_check_image_quality),
            ("analyse_image", toolset.analyse_image, mock_analyse_image),
        ):
            if callback is not mock:
                toolset.check_access(operation, state.session_id, permission_context(state), approval_id)
        if state.goal == "retake_photo":
            state.goal = "capture_photo"
        image = toolset.capture_image()

        if not isinstance(image, str) or not image.strip() or len(image) > 2048:
            raise ValueError("Image capture returned an invalid reference")

        quality = toolset.check_image_quality(image)
        if not isinstance(quality, dict) or type(quality.get("acceptable")) is not bool:
            raise ValueError("Image quality check returned an invalid result")

        if not quality["acceptable"]:

            if state.error_count >= 2:

                return handle_error(state, action)

            state.error_count += 1
            state.stage = "retake_image"
            state.plan = build_plan(state, state.goal)

            authorize_action("retake_image", state, toolset)
            response = request_permission("retake_image", state)

            response.message = (
                "The photograph is unclear. "
                "May I take another photograph?"
            )

            response.data = quality

            return response

        analysis = toolset.analyse_image(image)
        if not isinstance(analysis, dict):
            raise ValueError("Image analysis returned an invalid result")

        update_state(state, {
            "action": action,
            "image_path": image
        })

        state.error_count = 0

        response = advance(state, toolset)
        response.data["analysis"] = analysis

        return response

    elif action == "generate_listing":

        listing = toolset.generate_listing(
            deepcopy(state.product)
        )

        if not isinstance(listing, dict):
            raise ValueError("Invalid listing")

        if not listing.get("title"):
            raise ValueError("Missing listing title")

        update_state(state, {
            "action": action,
            "listing": listing
        })

    elif action == "submit_listing":

        if not state.submission_payload:
            raise ValueError("Missing submission payload")

        result = toolset.submit_listing(
            deepcopy(state.submission_payload),
            approval_id
        )

        if not isinstance(result, dict) or result.get("success") is not True:
            raise RuntimeError("Submission failed")
        if not isinstance(result.get("listing_id"), str) or not result["listing_id"].strip():
            raise RuntimeError("Submission receipt missing")
        # Submission is not verified live publication. Never return an unverified link.
        result = {key: value for key, value in result.items()
                  if key not in {"url", "link", "listing_url", "product_url"}}
        result["publication_verified"] = False

        update_state(state, {
            "action": action,
            "result": result
        })

        state.error_count = 0

        message = (
            "Listing submitted successfully in simulation."
            if result.get("simulated")
            else "Listing submitted; publication has not been verified."
        )

        return AgentResponse(
            message=message,
            action="completed",
            data=deepcopy(result)
        )

    else:

        update_state(state, {
            "action": action
        })

    state.error_count = 0

    return advance(state, toolset)


# Handle rejected permissions

def handle_rejection(action, state):

    state.stage = "paused"
    state.plan = []

    if action == "confirm_details":

        state.confirmed_fields.clear()
        state.stage = "editing_details"

        return AgentResponse(
            message="Which product details should I change?",
            action="edit_details"
        )

    if action == "approve_image":

        state.product.image_path = None
        state.image_approved = False
        state.listing = None
        state.listing_approved = False
        state.submission_payload = None
        state.submission_approved = False

    elif action == "approve_listing":

        state.listing = None
        state.listing_approved = False
        state.submission_payload = None
        state.submission_approved = False

    return AgentResponse(
        message="Operation cancelled. Say resume to continue.",
        action="paused"
    )


# Repeat unresolved permission requests

def repeat_permission(state):

    action = state.pending_action

    response = AgentResponse(
        message=PERMISSION_PROMPTS[action],
        action=action,
        requires_permission=True
    )

    response = prepare_preview(response, action, state)

    response.message = (
        "Please clearly say yes or no. "
        + response.message
    )

    return response


# Understand incoming messages

def handle_message(message, state, toolset, extractor):

    intent = classify_intent(message, state)
    text = normalize_message(message)

    if state.submission_result is not None:
        return advance(state, toolset)

    if intent == Intent.HUMAN_ESCALATION:
        return escalate_to_human(state)

    if state.human_required:
        return advance(state, toolset)

    # Handle product corrections

    if intent == Intent.EDIT_DETAILS:

        clear_permissions(state)

        state.stage = "editing_details"
        state.goal = "publish_listing"
        state.plan = []

        return AgentResponse(
            message="Which product details would you like to change?",
            action="edit_details"
        )

    # Handle photography requests

    if intent == Intent.CAPTURE_IMAGE:

        clear_permissions(state)

        state.goal = "capture_photo"

        return advance(state, toolset)

    if intent == Intent.RETAKE_IMAGE:

        clear_permissions(state)

        state.goal = "retake_photo"

        return advance(state, toolset)

    # Handle marketplace selection

    if intent == Intent.SELECT_MARKETPLACE:

        clear_permissions(state)

        state.marketplace = MARKETPLACES[text]
        state.submission_payload = None
        state.submission_approved = False

        return advance(state, toolset)

    # Handle outstanding permission requests

    if state.pending_action:

        action = state.pending_action

        if intent == Intent.APPROVE:

            decision = resolve_permission(message, state)

        elif intent == Intent.REJECT:

            decision = resolve_permission(message, state)

        else:

            return repeat_permission(state)

        if decision is True:

            try:

                return execute_action(
                    action, state, toolset
                )

            except Exception:

                logging.exception(
                    "Operation failed: %s", action
                )

                return handle_error(state, action)

        if decision is False:

            return handle_rejection(action, state)

        return advance(state, toolset)

    # Resume paused operations

    if state.stage == "paused":

        if intent == Intent.RESUME:
            return advance(state, toolset)

        return AgentResponse(
            message="Say resume to continue.",
            action="paused"
        )

    if intent in (
        Intent.APPROVE,
        Intent.REJECT,
        Intent.RESUME,
        Intent.GREETING
    ):

        return advance(state, toolset)

    # Handle unrelated or unclear messages

    if intent == Intent.UNKNOWN:

        if state.stage in (
            "collecting_details",
            "collect_details"
        ):

            return advance(state, toolset)

        return AgentResponse(
            message=(
                "I did not understand. "
                "Please tell me what you would like to do."
            )
        )

    # Extract product details

    details = extract_details(
        message, state, extractor
    )

    if state.stage == "editing_details" and not details:

        return AgentResponse(
            message=(
                "Please specify the new detail. "
                "For example, price is 800."
            ),
            action="edit_details"
        )

    update_product(state, details)

    return advance(state, toolset)


def handle_routed_action(message, state, toolset, extractor, decision):
    """Use model intent for planning and the original user turn for consent."""
    if decision["action"] == "escalate" or state.human_required:
        return escalate_to_human(state)
    if state.submission_result is not None:
        return advance(state, toolset)
    if state.pending_action and explicit_permission(message) is not None:
        action = state.pending_action
        approved = resolve_permission(message, state)
        if approved is True:
            return execute_action(action, state, toolset)
        if approved is False:
            return handle_rejection(action, state)
        return advance(state, toolset)

    action = decision["action"]
    if action in {"feedback_positive", "feedback_negative", "feedback_suggestion"}:
        kind = action.removeprefix("feedback_")
        return AgentResponse(
            "Thanks for the feedback." if kind != "negative" else
            "Thanks for telling me. What should I change?",
            action="feedback", data={"kind": kind},
        )
    if action == "pause":
        clear_permissions(state)
        state.stage = "paused"
        return AgentResponse(message="The workflow is paused.", action="paused")
    if action == "recommend_price":
        if toolset.recommend_price is not mock_recommend_price:
            toolset.check_access(action, state.session_id, permission_context(state))
        result = toolset.recommend_price(deepcopy(state.product))
        if not isinstance(result, dict):
            raise ValueError("Invalid pricing result")
        price = result.get("recommended_price")
        if type(price) not in (float, int) or not math.isfinite(price) or price <= 0:
            return AgentResponse("I don't have enough pricing information to suggest a price.",
                                 action=action)
        simulated = result.get("simulated") is True
        label = "Demo price (not live market data)" if simulated else "Suggested price"
        return AgentResponse(
            f"{label}: ₹{price:g} per item. Tell me the price you'd like to use.",
            action=action, data={"recommended_price": price, "currency": "INR",
                                 "simulated": simulated},
        )
    if state.stage == "paused" and action == "details":
        return AgentResponse("Say resume to continue.", action="paused")
    if action in {"capture_photo", "retake_photo", "publish_listing"}:
        clear_permissions(state)
        state.goal = action
    if action == "marketplace" and decision["marketplace"] in MARKETPLACES.values():
        if state.submission_result is not None:
            return advance(state, toolset)
        if decision["marketplace"] != state.marketplace:
            clear_permissions(state)
            state.marketplace = decision["marketplace"]
            state.submission_payload = None
            state.submission_approved = False
    if action in {"details", "publish_listing"} and explicit_permission(message) is None:
        details = extract_details(message, state, extractor)
        if details:
            update_product(state, details)
    if state.pending_action:
        return repeat_permission(state)
    return advance(state, toolset)


# Generate and remember the final response

def finalize_response(response, state):

    response.message = generate_response(
        response, state
    )

    save_message(
        state,
        "assistant",
        response.message
    )

    # Remember the exact field requested

    if response.action == "ask_question":

        requested_field = response.data.get(
            "requested_field"
        )

        if requested_field:

            state.history[-1]["requested_field"] = (
                requested_field
            )

    return response


# Main entry point

def process_message(
    message,
    state,
    toolset=None,
    extractor=None,
    decision=None
):

    if toolset is None:
        toolset = tools

    if not isinstance(message, str) or not message.strip():

        return AgentResponse(
            message="I did not understand. Please try again."
        )

    save_message(state, "user", message)

    try:

        if decision is None:
            response = handle_message(message, state, toolset, extractor)
        else:
            response = handle_routed_action(message, state, toolset, extractor, decision)

    except Exception:

        logging.exception("Agent processing failed")

        response = handle_error(state, state.stage)

    return finalize_response(response, state)
