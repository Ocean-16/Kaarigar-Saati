
from agent.conversation import (
    find_missing_fields,
    find_unconfirmed_fields
)


def build_plan(state, goal="publish_listing"):

    if state.human_required:
        return ["human_escalation"]

    if state.submission_result is not None:
        return ["completed"]

    if goal == "capture_photo":

        if not state.product.image_path:
            return ["capture_image", "approve_image"]

        if not state.image_approved:
            return ["approve_image"]

        return ["photo_ready"]

    if goal == "retake_photo":
        return ["retake_image", "approve_image"]

    if goal != "publish_listing":
        raise ValueError("Unsupported goal")

    plan = []

    missing = find_missing_fields(state.product)
    unconfirmed = find_unconfirmed_fields(state)

    # Product information prerequisites

    if missing:
        plan.append("collect_details")

    if missing or unconfirmed:
        plan.append("confirm_details")

    # Photograph prerequisites

    needs_capture = not state.product.image_path

    needs_image_approval = (
        needs_capture or not state.image_approved
    )

    if needs_capture:
        plan.append("capture_image")

    if needs_image_approval:
        plan.append("approve_image")

    # Listing prerequisites

    needs_listing = (
        state.listing is None
        or bool(missing)
        or bool(unconfirmed)
        or needs_image_approval
    )

    if needs_listing:
        plan.append("generate_listing")

    if needs_listing or not state.listing_approved:
        plan.append("approve_listing")

    # Marketplace prerequisites

    if not state.marketplace:
        plan.append("select_marketplace")

    # Final submission

    plan.append("submit_listing")

    return plan


def decide_next_action(state, goal="publish_listing"):

    plan = build_plan(state, goal)

    return plan[0]
