from contextlib import asynccontextmanager
import asyncio
import logging
import os
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints
from typing import Annotated

from .agent_adapter import attach_photo, make_chatbot
from .database import db, initialize, new_id, save_conversation, save_product, submit_listing
from .storage import save_image
from .voice_api import create_voice_service, router as voice_router
from voice.speech import VoiceSetupError


@asynccontextmanager
async def lifespan(app):
    initialize()
    voice_service = create_voice_service()
    app.state.voice_service = voice_service
    try:
        if os.getenv("KAARIGAR_VOICE_PRELOAD") == "1":
            try:
                voice_service.startup(languages=("en", "hi", "as", "te"))
            except (VoiceSetupError, ImportError, OSError, RuntimeError):
                logging.warning("Voice preloading failed. Verify the local speech models and dependencies.")
        yield
    finally:
        await asyncio.to_thread(voice_service.close)


app = FastAPI(title="Kaarigar Saathi mobile demo", lifespan=lifespan)
WEB_DIR = Path(__file__).resolve().parents[1] / "web"
app.mount("/web-assets", StaticFiles(directory=WEB_DIR / "assets"), name="web-assets")
Market = Literal["Amazon Karigar", "Flipkart"]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]


@app.get("/", include_in_schema=False)
def website():
    return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-cache"})


def session(authorization: str = Header(default="")):
    token = authorization.removeprefix("Bearer ")
    with db() as c:
        if not authorization.startswith("Bearer ") or not c.execute("SELECT 1 FROM sessions WHERE id=?", (token,)).fetchone():
            raise HTTPException(401, "Start a demo session")
    return token


app.include_router(voice_router, dependencies=[Depends(session)])


class Product(BaseModel):
    market: Market
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    description: ShortText
    image_id: str


class Decision(BaseModel):
    decision: Literal["approve", "reject"]


class Submission(BaseModel):
    product_id: str
    approval_id: str = Field(min_length=1)


class Message(BaseModel):
    message: ShortText
    market: Market
    language: Literal["en", "hi", "te", "kn", "hi-en", "te-en"] = "en"
    voice_question: bool = False


class PhotoAttachment(BaseModel):
    image_id: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
    request_id: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")] | None = None


def agent_factory():
    return make_chatbot


@app.post("/sessions")
def create_session():
    token = new_id()
    with db() as c:
        c.execute("INSERT INTO sessions VALUES(?)", (token,))
    return {"token": token}


@app.post("/images")
async def upload(request: Request, owner=Depends(session)):
    image = bytearray()
    async for chunk in request.stream():
        if len(image) + len(chunk) > 8 * 1024 * 1024:
            raise HTTPException(413, "Photo exceeds 8 MB")
        image.extend(chunk)
    return {"image_id": save_image(bytes(image), owner)}


@app.get("/images/{image_id}")
def photo(image_id: str, owner=Depends(session)):
    with db() as c:
        row = c.execute("SELECT jpeg FROM images WHERE id=? AND session=?", (image_id, owner)).fetchone()
    if not row:
        raise HTTPException(404, "Photo unavailable")
    return Response(row["jpeg"], media_type="image/jpeg")


@app.post("/products")
def draft(data: Product, owner=Depends(session)):
    return {"product_id": save_product({**data.model_dump(), "session": owner})}


@app.post("/products/{product_id}/decision")
def decide(product_id: str, data: Decision, owner=Depends(session)):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT status,approval FROM products WHERE id=? AND session=?", (product_id, owner)).fetchone()
        if not row:
            raise HTTPException(404, "Listing unavailable")
        target = "approved" if data.decision == "approve" else "rejected"
        if row["status"] == target:
            return {"status": target, "approval_id": row["approval"]}
        if row["status"] == "submitted" or (target == "approved" and row["status"] != "draft"):
            raise HTTPException(409, "Create a new draft to change this listing")
        approval = new_id() if target == "approved" else None
        c.execute("UPDATE products SET status=?,approval=? WHERE id=?", (target, approval, product_id))
    return {"status": target, "approval_id": approval}


@app.post("/submissions")
def submit(data: Submission, owner=Depends(session)):
    return submit_listing({"product_id": data.product_id, "session": owner}, data.approval_id)


@app.get("/submissions")
def submission_history(owner=Depends(session)):
    with db() as connection:
        rows = connection.execute(
            "SELECT id AS product_id, market, title, description, receipt FROM products "
            "WHERE session=? AND status='submitted' AND receipt IS NOT NULL ORDER BY rowid DESC",
            (owner,),
        ).fetchall()
    return {"listings": [dict(row) for row in rows]}


@app.post("/conversation")
def chat(data: Message, owner=Depends(session), factory=Depends(agent_factory)):
    bot = factory(owner, market=data.market, language=data.language)
    reply = bot.chat(data.message, voice_question=True) if data.voice_question else bot.chat(data.message)
    save_conversation(owner, {"artisan": data.message, "assistant": reply})
    result = bot.last_result or {}
    decision = getattr(bot, "last_decision", None)
    reply_language = decision.get("language", data.language) if isinstance(decision, dict) else data.language
    spoken = getattr(bot, "voice_text", None)
    return {
        "reply": reply,
        "reply_language": reply_language,
        "spoken": spoken if isinstance(spoken, str) else reply,
        "mock": False,
        "agent_result": bot.last_result,
        "route": bot.last_route,
        "sources": result.get("sources", []),
        "knowledge_found": result.get("knowledge_found"),
        "live_verified": result.get("live_verified", False),
    }


@app.post("/conversation/photo")
def conversation_photo(data: PhotoAttachment, owner=Depends(session), factory=Depends(agent_factory)):
    bot = factory(owner)
    response = attach_photo(bot, data.image_id, data.request_id)
    return {
        "reply": response.message,
        "agent_result": {"action": response.action, "data": response.data,
                         "requires_permission": response.requires_permission},
    }


@app.post("/images/{image_id}/analysis")
def analyse_photo(image_id: str, owner=Depends(session)):
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from intelligence.product_analyser import analyse_product

    with db() as c:
        row = c.execute("SELECT jpeg FROM images WHERE id=? AND session=?", (image_id, owner)).fetchone()
    if not row:
        raise HTTPException(404, "Photo unavailable")
    with TemporaryDirectory() as folder:
        path = Path(folder) / "product.jpg"
        path.write_bytes(row["jpeg"])
        result = analyse_product(path)
    result.pop("error", None)
    if result.get("product_data"):
        result["product_data"].pop("image_path", None)
    return result



@app.post("/assistance")
def help_request(data: Message, owner=Depends(session)):
    ticket = new_id()
    with db() as c:
        c.execute("INSERT INTO assistance VALUES(?,?,?)", (ticket, owner, data.message))
    return {"ticket": ticket, "simulated": True}
