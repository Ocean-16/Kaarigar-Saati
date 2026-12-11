"""Bind Person 4 agent operations to the authenticated Person 2 session."""
from contextlib import contextmanager
from dataclasses import asdict, replace
from io import BytesIO
import json
import re

from fastapi import HTTPException
from PIL import Image

from agent.chatbot import Chatbot
from agent.memory import update_product
from agent.session_store import session_file_lock
from rag.web_search import WebSearch
from agent.orchestrator import finalize_response, prepare_preview, request_camera
from agent.permissions import permission_context, request_permission
from shared.schemas import AgentResponse, AgentState, ProductData

from .database import db, db_path, submit_confirmed_agent_listing


class BackendAgentStore:
    def __init__(self, owner, market=None, language=None):
        self.owner = owner
        self.market = market
        self.language = language

    @contextmanager
    def edit(self, session_id):
        if session_id != self.owner or not re.fullmatch(r"[a-f0-9]{32}", session_id):
            raise HTTPException(401, "Start a demo session")
        database = db_path()
        directory = database.parent / f".{database.name}.agent-locks"
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with session_file_lock(directory / session_id):
            with db() as connection:
                require_session(connection, session_id)
                row = connection.execute("SELECT state FROM agent_states WHERE session=?", (session_id,)).fetchone()
            if row:
                saved = json.loads(row["state"])
                saved["product"] = ProductData(**saved["product"])
                state = AgentState(**saved)
            else:
                state = AgentState(session_id=session_id, language=self.language or "en")
            if self.market and state.marketplace != self.market:
                state = AgentState(session_id=session_id, marketplace=self.market,
                                   public_subject=self.market, language=self.language or "en")
            if self.language:
                state.language = self.language
            yield state
            with db() as connection:
                connection.execute(
                    "INSERT INTO agent_states VALUES (?,?) ON CONFLICT(session) DO UPDATE SET state=excluded.state",
                    (session_id, json.dumps(asdict(state), ensure_ascii=False, allow_nan=False)),
                )


def require_session(connection, owner):
    if connection.execute("SELECT 1 FROM sessions WHERE id=?", (owner,)).fetchone() is None:
        raise HTTPException(401, "Start a demo session")


def photo_row(connection, owner, image_id):
    return connection.execute("SELECT jpeg FROM images WHERE id=? AND session=?", (image_id, owner)).fetchone()


def make_chatbot(owner, market=None, language=None, *, client=None, routing=None):
    store = BackendAgentStore(owner, market, language)
    bot = Chatbot(session_id=owner, store=store, client=client, routing=routing)

    bot.knowledge_engine.web = WebSearch()

    def authorize(action, session_id, context, approval_id):
        if session_id != owner or action in {"capture_image", "retake_image"}:
            return False
        with db() as connection:
            require_session(connection, owner)
            if action in {"approve_image", "attach_image", "check_image_quality", "analyse_image",
                          "prepare_listing", "submit_listing"}:
                product = context.get("product", {})
                return photo_row(connection, owner, product.get("image_path")) is not None
        return True

    def inspect_photo(image_id):
        with db() as connection:
            photo = photo_row(connection, owner, image_id)
        if photo is None:
            raise HTTPException(404, "Photo unavailable")
        with Image.open(BytesIO(photo["jpeg"])) as picture:
            return {"width": picture.width, "height": picture.height, "format": picture.format}

    def quality(image_id):
        metadata = inspect_photo(image_id)
        acceptable = min(metadata["width"], metadata["height"]) >= 256
        return {"acceptable": acceptable, "issues": [] if acceptable else ["resolution_too_low"], **metadata}

    def prepare(listing, marketplace):
        return {
            "market": marketplace, "title": listing.get("title"), "description": listing.get("description"),
            "image_id": listing.get("image_path"), "price": listing.get("price"),
            "quantity": listing.get("quantity"), "simulated": True,
        }

    bot.toolset = replace(
        bot.toolset, authorize=authorize, capture_image=None, check_image_quality=quality,
        analyse_image=inspect_photo, prepare_payload=prepare,
        submit_listing=lambda payload, approval_id: submit_confirmed_agent_listing(owner, payload, approval_id),
    )
    return bot


def attach_photo(bot, image_id, request_id=None):
    """Accept an upload as a preview. A separate user turn must approve it."""
    with bot.store.edit(bot.session_id) as state:
        if state.submission_result is not None or state.human_required or state.stage == "paused":
            raise HTTPException(409, "Photo workflow is not active")
        camera = state.camera_request
        if request_id is not None and (not camera or request_id != camera["request_id"]):
            raise HTTPException(409, "Camera request is stale")
        if camera and camera["operation"] == "retake_image" and image_id == camera["previous_image_id"]:
            raise HTTPException(409, "Take a replacement photograph")
        context = permission_context(state)
        context["product"]["image_path"] = image_id
        try:
            bot.toolset.check_access("attach_image", state.session_id, context)
        except PermissionError as error:
            raise HTTPException(404, "Photo unavailable") from error
        quality = bot.toolset.check_image_quality(image_id)
        if not quality["acceptable"]:
            state.pending_action = None
            state.permissions.clear()
            response = request_camera(state, bot.toolset, "retake_image")
            state.camera_request["previous_image_id"] = image_id
            response.message = "Upload a higher-resolution product photograph."
            response.data["quality"] = quality
            return finalize_response(response, state)
        analysis = bot.toolset.analyse_image(image_id)
        state.camera_request = None
        if state.goal == "retake_photo":
            state.goal = "capture_photo"
        update_product(state, {"image_path": image_id})
        # Reattaching the same image preserves an already completed approval.
        if state.image_approved:
            return finalize_response(AgentResponse(
                "This photograph is already approved.", action="photo_ready", data=analysis,
            ), state)
        state.pending_action = None
        state.permissions.clear()
        state.stage = "approve_image"
        response = prepare_preview(request_permission("approve_image", state), "approve_image", state)
        response.data["analysis"] = analysis
        return finalize_response(response, state)
