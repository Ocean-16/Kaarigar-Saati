"""Test the production agent wiring with scripted inference and a real SQLite backend."""
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from .agent_adapter import make_chatbot
from .api import agent_factory, app
from .database import db, submit_confirmed_agent_listing
from agent.llm import LLMError


class AgentBackendTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        environment = patch.dict("os.environ", {"KAARIGAR_DB": str(Path(scratch.name) / "test.db")})
        environment.start()
        self.addCleanup(environment.stop)

        def factory(owner, market=None, language=None):
            client = Mock()
            client.generate_json.side_effect = LLMError("Draft service unavailable in test")
            routing = Mock()
            routing.route.return_value = {"route": "agent_action", "action": "publish_listing",
                                           "marketplace": "", "language": language or "en"}
            bot = make_chatbot(owner, market, language, client=client, routing=routing)
            bot.extractor = lambda *_: {
                "name": "Basket", "description": "Handwoven basket", "material": "bamboo",
                "price": 350, "quantity": 3, "category": "Basketry",
            }
            return bot

        app.dependency_overrides[agent_factory] = lambda: factory
        self.addCleanup(app.dependency_overrides.pop, agent_factory, None)
        self.client = self.enterContext(TestClient(app))
        self.owner = self.client.post("/sessions").json()["token"]
        self.other = self.client.post("/sessions").json()["token"]
        self.headers = {"Authorization": f"Bearer {self.owner}"}

    def message(self, text, *, voice_question=False):
        response = self.client.post("/conversation", headers=self.headers, json={
            "message": text, "language": "en", "market": "Flipkart",
            "voice_question": voice_question,
        })
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["agent_result"]

    def upload(self, size=300):
        jpeg = BytesIO()
        Image.new("RGB", (size, size)).save(jpeg, format="JPEG")
        return self.client.post("/images", headers=self.headers, content=jpeg.getvalue()).json()["image_id"]

    def attach(self, image_id, headers=None):
        return self.client.post("/conversation/photo", headers=headers or self.headers,
                                json={"image_id": image_id})

    def test_agent_and_backend_complete_one_consent_bound_listing(self):
        self.assertEqual(self.message("List three baskets: ₹350 each, 3 available")["action"], "confirm_details")
        self.assertEqual(self.message("yes")["action"], "upload_image")
        image_id = self.upload()
        denied = self.attach(image_id, {"Authorization": f"Bearer {self.other}"})
        self.assertEqual(denied.status_code, 404)

        preview = self.attach(image_id).json()["agent_result"]
        self.assertEqual(preview["action"], "approve_image")
        self.assertEqual(preview["data"]["analysis"]["width"], 300)
        self.assertTrue(preview["requires_permission"])
        self.assertEqual(self.message("yes")["action"], "generate_listing")
        self.assertEqual(self.message("yes")["action"], "approve_listing")
        proposal = self.message("yes")
        self.assertEqual(proposal["action"], "submit_listing")
        self.assertEqual(proposal["data"]["price"], 350.0)
        with db() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM products").fetchone()[0], 0)

        self.assertEqual(self.message("yes", voice_question=True)["action"], "use_screen_controls")
        with db() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM products").fetchone()[0], 0)
        response = self.message("yes")
        self.assertEqual(response["action"], "completed")
        self.assertTrue(response["data"]["simulated"])
        self.assertEqual(self.message("yes")["data"]["receipt"], response["data"]["receipt"])
        with db() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM products").fetchone()[0], 1)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM agent_states").fetchone()[0], 1)

    def test_review_rejects_small_image(self):
        photo = self.upload(16)
        response = self.attach(photo)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["agent_result"]["action"], "upload_image")

    def test_backend_retry_cannot_change_approved_snapshot(self):
        image = self.upload()
        payload = {"market": "Flipkart", "title": "Basket", "description": "Handwoven",
                   "image_id": image, "price": 350, "quantity": 3}
        first = submit_confirmed_agent_listing(self.owner, payload, "test-approval")
        self.assertEqual(first, submit_confirmed_agent_listing(self.owner, payload, "test-approval"))
        with self.assertRaises(HTTPException) as caught:
            submit_confirmed_agent_listing(self.owner, {**payload, "price": 351}, "test-approval")
        self.assertEqual(caught.exception.status_code, 409)
