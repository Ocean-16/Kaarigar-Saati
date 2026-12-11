import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from backend.api import app
from backend.assistant import answer
from agent.llm import LLMError
from agent.session_store import SessionStore


class TeamIntegration(unittest.TestCase):
    def test_assistant_history_is_owned_and_actions_use_mobile_ui(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"KAARIGAR_DB": str(Path(folder)/"test.db")}):
            with patch("rag.router.IntelligentRouter.route", return_value={"route":"conversation", "language":"en"}), patch("agent.llm.OllamaClient.generate_text", return_value="Hello artisan"):
                self.assertEqual(answer("one", "hello", "Flipkart", "en")["reply"], "Hello artisan")
            store = SessionStore(Path(folder)/"assistant")
            with store.edit("one") as state:
                self.assertEqual(len(state.history), 2)
            with store.edit("two") as state:
                self.assertEqual(state.history, [])
            with patch("rag.router.IntelligentRouter.route", return_value={"route":"agent_action"}):
                self.assertEqual(answer("one", "approve", "Flipkart", "en")["route"], "mobile_action")
            with patch("rag.router.IntelligentRouter.route", side_effect=LLMError("offline")):
                self.assertEqual(answer("one", "hello", "Flipkart", "en")["route"], "unavailable")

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
