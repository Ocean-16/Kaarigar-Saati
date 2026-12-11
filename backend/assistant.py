"""The conversational agent advises; mobile buttons own listing actions."""
import os
from pathlib import Path

from fastapi import HTTPException


class MobileAction(Exception):
    pass


class HelpRouter:
    def __init__(self, router):
        self.router = router

    def route(self, *args, **kwargs):
        decision = self.router.route(*args, **kwargs)
        if decision["route"] == "agent_action":
            raise MobileAction()
        return decision


def answer(owner, message, market, language):
    from agent.chatbot import Chatbot
    from agent.llm import LLMError, llm
    from agent.session_store import SessionStore
    from rag.router import IntelligentRouter

    database = Path(os.environ.get("KAARIGAR_DB", Path(__file__).with_name("data") / "app.sqlite3"))
    store = SessionStore(database.parent / "assistant")
    client = llm
    with store.edit(owner) as state:
        state.language = language
        if state.marketplace != market:
            state.marketplace = market
            state.public_subject = market
            state.history = []
    bot = Chatbot(session_id=owner, store=store, client=client,
                  routing=HelpRouter(IntelligentRouter(client)))
    try:
        reply = bot.chat(message)
    except MobileAction:
        reply = ("ఫోటో, ఉత్పత్తి వివరాలు, ఆమోదం కోసం యాప్‌లోని బటన్‌లను ఉపయోగించండి."
                 if language == "te" else
                 "Use the app buttons to take a photo, edit details or approve a listing. For human assistance, choose Request human help.")
        return {"reply": reply, "mock": False, "route": "mobile_action", "sources": []}
    except LLMError as error:
        raise HTTPException(503, "Saathi is unavailable. Start Ollama and install the configured SAATI_MODEL, then retry.") from error
    result = bot.last_result or {}
    return {"reply": reply, "mock": False, "route": bot.last_route,
            "sources": result.get("evidence", []),
            "knowledge_found": result.get("knowledge_found"),
            "live_verified": result.get("live_verified", False)}
