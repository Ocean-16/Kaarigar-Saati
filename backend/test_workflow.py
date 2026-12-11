"""Run from the repo root with python -m unittest backend.test_workflow."""
import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from PIL import Image

from .api import app
from .database import db


class MobileWorkflow(unittest.TestCase):
    def test_marketplace_workflows(self):
        with patch("backend.api.make_chatbot", side_effect=lambda owner, market, language: Mock(chat=Mock(return_value=market + " help"), last_result=None, last_route="conversation")), tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"KAARIGAR_DB": str(Path(folder) / "test.db")}), TestClient(app) as client:
            headers = {"Authorization": "Bearer " + client.post("/sessions").json()["token"]}
            other = {"Authorization": "Bearer " + client.post("/sessions").json()["token"]}
            jpeg = BytesIO()
            Image.new("RGB", (16, 16)).save(jpeg, format="JPEG")
            self.assertEqual(client.post("/images", headers=headers, content=b"invalid").status_code, 422)
            photo = client.post("/images", headers=headers, content=jpeg.getvalue()).json()["image_id"]
            self.assertEqual(client.get("/images/" + photo, headers=headers).content, jpeg.getvalue())
            self.assertEqual(client.get("/images/" + photo, headers=other).status_code, 404)
            receipts = {}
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
                    receipts[market] = receipt["receipt"]
                message = dict(message="What next?", market=market, language="te")
                self.assertIn(market, client.post("/conversation", headers=headers, json=message).json()["reply"])
                self.assertIn("ticket", client.post("/assistance", headers=headers, json=message).json())
            with TestClient(app) as reopened:
                history = reopened.get("/submissions", headers=headers).json()["listings"]
                self.assertEqual(len(history), 2)
                self.assertEqual({item["market"]: item["receipt"] for item in history}, receipts)
                self.assertEqual(reopened.get("/submissions", headers=other).json(), {"listings": []})
                self.assertEqual(reopened.get("/submissions").status_code, 401)
            with db() as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM messages").fetchone()[0], 4)
