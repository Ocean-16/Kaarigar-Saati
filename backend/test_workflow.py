"""Run from the repo root with python -m unittest backend.test_workflow."""
import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from PIL import Image

from .agent_adapter import make_chatbot
from .api import agent_factory, app
from .database import db


class MobileWorkflow(unittest.TestCase):
    def setUp(self):
        def factory(owner, market=None, language=None):
            routing = Mock()
            routing.route.return_value = {"route": "conversation", "language": language or "en"}
            client = Mock()
            client.generate_text.return_value = f"Ready to work on {market}."
            return make_chatbot(owner, market, language, client=client, routing=routing)
        app.dependency_overrides[agent_factory] = lambda: factory
        self.addCleanup(app.dependency_overrides.pop, agent_factory, None)

    def test_marketplace_workflows(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"KAARIGAR_DB": str(Path(folder) / "test.db")}), TestClient(app) as client:
            headers = {"Authorization": "Bearer " + client.post("/sessions").json()["token"]}
            other = {"Authorization": "Bearer " + client.post("/sessions").json()["token"]}
            jpeg = BytesIO()
            Image.new("RGB", (16, 16)).save(jpeg, format="JPEG")
            self.assertEqual(client.post("/images", headers=headers, content=b"invalid").status_code, 422)
            photo = client.post("/images", headers=headers, content=jpeg.getvalue()).json()["image_id"]
            self.assertEqual(client.get("/images/" + photo, headers=headers).content, jpeg.getvalue())
            self.assertEqual(client.get("/images/" + photo, headers=other).status_code, 404)
            for market in ("Amazon Karigar", "Flipkart"):
                data = dict(market=market, title="Scarf", description="Striped border", image_id=photo)
                self.assertEqual(client.post("/products", json=data, headers=other).status_code, 404)
                for decision in ("reject", "approve"):
                    product = client.post("/products", json=data, headers=headers).json()["product_id"]
                    endpoint = "/products/" + product + "/decision"
                    submission = {"product_id": product, "approval_id": "unapproved"}
                    self.assertEqual(client.post("/submissions", headers=headers, json=submission).status_code, 409)
                    result = client.post(endpoint, headers=headers, json={"decision": decision}).json()
                    if decision == "reject":
                        self.assertEqual(client.post(endpoint, headers=headers, json={"decision":"approve"}).status_code, 409)
                        continue
                    submission["approval_id"] = result["approval_id"]
                    self.assertEqual(client.post("/submissions", headers=other, json=submission).status_code, 409)
                    receipt = client.post("/submissions", headers=headers, json=submission).json()
                    self.assertTrue(receipt["simulated"])
                    self.assertEqual(receipt["market"], market)
                    self.assertEqual(client.post("/submissions", headers=headers, json=submission).json(), receipt)
                message = dict(message="What next?", market=market, language="te")
                self.assertIn(market, client.post("/conversation", headers=headers, json=message).json()["reply"])
                self.assertIn("ticket", client.post("/assistance", headers=headers, json=message).json())
            with db() as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM messages").fetchone()[0], 4)
