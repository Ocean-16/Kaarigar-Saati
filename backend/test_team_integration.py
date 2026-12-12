import os
import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from backend.api import app
from agent.llm import LLMError
from backend.agent_adapter import BackendAgentStore


class TeamIntegration(unittest.TestCase):
    def test_voice_registration_follow_up_reuses_reviewed_marketplace_faq(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = {"KAARIGAR_DB": str(Path(folder) / "test.db"),
                     "SAATI_WEB_DB": str(Path(folder) / "web.db"), "SAATI_OFFLINE": "1"}
            with (patch.dict(os.environ, paths), TestClient(app) as client,
                  patch("rag.hybrid_engine.is_fresh", return_value=True),
                  patch("rag.hybrid_engine.HybridEngine.select", side_effect=AssertionError("Unexpected generation")),
                  patch("rag.reranker.evidence_reranker.rerank", side_effect=OSError("offline"))):
                for market, check_context in (("Amazon Karigar", True), ("Flipkart", True), ("Amazon Karigar", False)):
                    owner = client.post("/sessions").json()["token"]
                    headers = {"Authorization": "Bearer " + owner}
                    questions = ["what docs do I need ?", "What documents are required to register?"]
                    if check_context:
                        questions.insert(0, "How to register in Amazon Karigar.")
                    for question in questions:
                        response = client.post("/conversation", headers=headers, json={
                            "market": market, "language": "en", "message": question,
                            "voice_question": question.startswith("How to register"),
                        })
                        response.raise_for_status()
                        reply = response.json()
                        self.assertEqual(reply["agent_result"]["verification_mode"], "reviewed_faq")
                        self.assertIn("GST registration", reply["reply"])
                        self.assertIn("mandatory seller requirements", reply["reply"])
                        self.assertIn("does not list every document it accepts as proof", reply["reply"])
                        self.assertEqual(reply["sources"][0]["url"],
                                         "https://sell.amazon.in/grow-your-business/amazon-karigar")
                        if check_context and market == "Flipkart" and question.startswith("How to register"):
                            classification = dict(route="conversation", topic="", facet="general",
                                                  follow_up=False, language="en", action="resume", marketplace="")
                            with (patch("agent.llm.OllamaClient.generate_json", return_value=classification),
                                  patch("agent.chatbot.Chatbot.conversation", return_value="You're welcome.")):
                                greeting = client.post("/conversation", headers=headers, json={
                                    "market": market, "language": "en", "message": "Thanks!",
                                })
                                self.assertEqual(greeting.json()["reply"], "You're welcome.")

    def test_registration_wording_and_language_with_unavailable_model(self):
        cases = (
            ("Amazon Karigar", "What docs do I need to register ?", "en", "GST registration"),
            ("Flipkart", "What docs do I need to register ?", "en", "GSTIN"),
            ("Amazon Karigar", "What do I need to register ??", "en", "GST registration"),
            ("Flipkart", "What do I need to register ??", "en", "GSTIN"),
            ("Amazon Karigar", "How to register in Amazon Karigar ?", "en", "apply directly"),
            ("Amazon Karigar", "How to register in Amazon Kari Gauri?", "en", "apply directly"),
            ("Flipkart", "How can I register?", "en", "GSTIN"),
            ("Flipkart", "How do I sign up for Flipkart?", "en", "GSTIN"),
            ("Flipkart", "docs?", "en", "GSTIN"),
            ("Amazon Karigar", "where do I apply", "en", "apply directly"),
            ("Amazon Karigar", "how can I start selling?", "en", "apply directly"),
            ("Amazon Karigar", "which papers?", "en", "GST registration"),
            ("Amazon Karigar", "Flipkart signup steps?", "en", "GSTIN"),
            ("Amazon Karigar", "ఏ పత్రాలు కావాలి?", "te", "GST"),
            ("Flipkart", "register ela?", "te-en", "GSTIN"),
            ("Amazon Karigar", "What papers do I need to sign up for Amazon Karigar?", "en",
             "GST registration"),
            ("Amazon Karigar", "Amazon Karigar lo register avvadaniki ye docs kaavali?", "te-en",
             "PAN kavali"),
            ("Flipkart", "ఫ్లిప్‌కార్ట్‌లో నమోదు కోసం ఏ పత్రాలు కావాలి?", "te", "వ్యాపార వివరాలు"),
            ("Flipkart", "Flipkart lo seller account ki em documents kavali and listing ante enti?",
             "te-en", "Listing ante customers ki kanipinche"),
        )
        with tempfile.TemporaryDirectory() as folder:
            paths = {"KAARIGAR_DB": str(Path(folder) / "test.db"),
                     "SAATI_WEB_DB": str(Path(folder) / "web.db"), "SAATI_OFFLINE": "1"}
            with (patch.dict(os.environ, paths), TestClient(app) as client,
                  patch("rag.hybrid_engine.is_fresh", return_value=True),
                  patch("agent.llm.OllamaClient.generate_json", side_effect=LLMError("offline")),
                  patch("rag.reranker.evidence_reranker.rerank", side_effect=OSError("offline"))):
                for market, question, locale, expected in cases:
                    with self.subTest(question=question):
                        owner = client.post("/sessions").json()["token"]
                        response = client.post(
                            "/conversation", headers={"Authorization": "Bearer " + owner},
                            json={"market": market, "language": "en", "message": question},
                        )
                        self.assertEqual(response.status_code, 200, response.text)
                        body = response.json()
                        self.assertEqual(body["agent_result"]["verification_mode"], "reviewed_faq")
                        self.assertEqual(body["reply_language"], locale)
                        self.assertNotIn("https://", body["spoken"])
                        self.assertIn(expected, body["reply"])
                        expected_market = "Flipkart" if question.startswith("Flipkart signup") else market
                        source = "https://seller.flipkart.com/faq" if expected_market == "Flipkart" else "https://sell.amazon.in/grow-your-business/amazon-karigar"
                        self.assertIn(source, body["reply"])
                        with BackendAgentStore(owner).edit(owner) as state:
                            self.assertEqual(state.language, locale)
                dated = client.post(
                    "/conversation", headers={"Authorization": "Bearer " + owner},
                    json={"market": "Flipkart", "language": "en",
                          "message": "Did Flipkart change the documents needed to register this month?"},
                )
                self.assertEqual(dated.json()["route"], "unavailable")
                other_program = client.post(
                    "/conversation", headers={"Authorization": "Bearer " + owner},
                    json={"market": "Flipkart", "language": "en",
                          "message": "What docs do I need to register for the Pottery Board?"},
                )
                self.assertEqual(other_program.json()["route"], "unavailable")

                headers = {"Authorization": "Bearer " + owner}
                client.post("/conversation", headers=headers, json={
                    "market": "Amazon Karigar", "language": "en",
                    "message": "How to register on Flipkart?",
                }).raise_for_status()
                follow_up = client.post("/conversation", headers=headers, json={
                    "market": "Amazon Karigar", "language": "en", "message": "what about the docs?",
                })
                self.assertEqual(follow_up.status_code, 200)
                self.assertEqual(follow_up.json()["sources"][0]["url"], "https://seller.flipkart.com/faq")

    def test_marketplace_faqs_survive_unavailable_answer_generation(self):
        question = "What docs are required to register in Amazon Karigar and what are listings mean ??"
        def model_reply(prompt, payload, schema):
            if "follow_up" in schema["properties"]:
                self.assertNotIn("listings mean", json.loads(payload)["message"])
                return {"route": "local_knowledge", "topic": "", "facet": "process",
                        "follow_up": False, "language": "en", "action": "resume", "marketplace": ""}
            raise LLMError("answer generation unavailable")
        with tempfile.TemporaryDirectory() as folder:
            paths = {"KAARIGAR_DB": str(Path(folder) / "test.db"),
                     "SAATI_WEB_DB": str(Path(folder) / "web.db"), "SAATI_OFFLINE": "1"}
            with (patch.dict(os.environ, paths), TestClient(app) as client,
                  patch("rag.hybrid_engine.is_fresh", return_value=True),
                  patch("agent.llm.OllamaClient.generate_json", side_effect=model_reply),
                  patch("rag.reranker.evidence_reranker.rerank", side_effect=OSError("no reranker"))):
                owner = client.post("/sessions").json()["token"]
                response = client.post(
                    "/conversation", headers={"Authorization": "Bearer " + owner},
                    json={"market": "Amazon Karigar", "language": "en", "message": question},
                )
                follow_up = client.post(
                    "/conversation", headers={"Authorization": "Bearer " + owner},
                    json={"market": "Amazon Karigar", "language": "en",
                          "message": "Can I apply without a handloom mark?"},
                )
                flipkart_replies = [
                    client.post(
                        "/conversation", headers={"Authorization": "Bearer " + owner},
                        json={"market": market, "language": "en",
                              "message": "What documents do I need to register on Flipkart?"},
                    )
                    for market in ("Amazon Karigar", "Flipkart")
                ]
        self.assertEqual(response.status_code, 200, response.text)
        reply = response.json()
        self.assertEqual(reply["agent_result"]["verification_mode"], "reviewed_faq")
        self.assertIn("GST registration", reply["reply"])
        self.assertIn("PAN", reply["reply"])
        self.assertIn("A product listing is the page shoppers see", reply["reply"])
        self.assertIn("https://sell.amazon.in/grow-your-business/amazon-karigar", reply["reply"])
        self.assertFalse(reply["live_verified"])
        self.assertEqual(follow_up.status_code, 200, follow_up.text)
        self.assertEqual(follow_up.json()["agent_result"]["verification_mode"], "reviewed_faq")
        self.assertIn("can apply to Amazon Karigar without a handloom mark", follow_up.json()["reply"])
        self.assertIn("before deciding whether you can join", follow_up.json()["reply"])
        for response in flipkart_replies:
            self.assertEqual(response.status_code, 200, response.text)
            self.assertIn("GSTIN is mandatory for taxable products", response.json()["reply"])
            self.assertEqual([source["url"] for source in response.json()["sources"]],
                             ["https://seller.flipkart.com/faq"])

    def test_assistant_history_is_scoped_to_session_and_marketplace(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"KAARIGAR_DB": str(Path(folder)/"test.db")}), TestClient(app) as client:
            owner = client.post("/sessions").json()["token"]
            other = client.post("/sessions").json()["token"]
            headers = {"Authorization": "Bearer " + owner}
            body = {"market": "Flipkart", "language": "en", "message": "Hello"}
            with patch("rag.router.IntelligentRouter.route", return_value={"route":"conversation", "language":"en"}), patch("agent.llm.OllamaClient.generate_text", return_value="Hello artisan"):
                reply = client.post("/conversation", json=body, headers=headers)
                self.assertEqual(reply.json()["reply"], "Hello artisan")
                with BackendAgentStore(owner).edit(owner) as state:
                    self.assertEqual(len(state.history), 2)
                with BackendAgentStore(other).edit(other) as state:
                    self.assertEqual(state.history, [])
                reply = client.post("/conversation", json={**body, "market":"Amazon Karigar"}, headers=headers)
                self.assertEqual(reply.status_code, 200)
                with BackendAgentStore(owner).edit(owner) as state:
                    self.assertEqual(state.marketplace, "Amazon Karigar")
                    self.assertEqual(len(state.history), 2)
            with patch("rag.router.IntelligentRouter.route", side_effect=LLMError("offline")):
                reply = client.post("/conversation", json={**body, "market":"Amazon Karigar"}, headers=headers)
                self.assertEqual(reply.json()["route"], "unavailable")

    def test_photo_analysis_ownership_and_no_automatic_draft(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"KAARIGAR_DB": str(Path(folder)/"test.db")}), TestClient(app) as client:
            headers = {"Authorization":"Bearer " + client.post("/sessions").json()["token"]}
            other = {"Authorization":"Bearer " + client.post("/sessions").json()["token"]}
            photo = BytesIO()
            Image.new("RGB", (16,16)).save(photo, format="JPEG")
            image = client.post("/images", headers=headers, content=photo.getvalue()).json()["image_id"]
            route = "/images/" + image + "/analysis"
            with patch("intelligence.product_analyser.analyse_product", return_value={"success":True,"product_data":{"name":"Scarf","image_path":"private"},"error":"private"}) as analyse:
                self.assertEqual(client.post(route, headers=other).status_code, 404)
                analyse.assert_not_called()
                response = client.post(route, headers=headers)
                self.assertEqual(response.status_code, 200)
                self.assertNotIn("private", response.text)
                from backend.database import db
                with db() as conn:
                    self.assertEqual(conn.execute("SELECT COUNT(*) FROM products").fetchone()[0], 0)
            # Actual image-quality implementation rejects a tiny featureless photo.
            result = client.post(route, headers=headers).json()
            self.assertEqual(result["status"], "retake_required")


if __name__ == "__main__":
    unittest.main()
