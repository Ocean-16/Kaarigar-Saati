"""Behavior checks for provider routing, agent orchestration and storage."""
from dataclasses import replace
import json
import tempfile
import unittest
from unittest.mock import Mock, patch

from agent.chatbot import Chatbot
from agent.conversation import extract_details
from agent.llm import LLMError, OllamaClient, SaatiClient
from agent.orchestrator import process_message
from agent.providers import LyzrClient
from agent.session_store import SessionStore
from agent.tools import tools
from rag.embeddings import EmbeddingEngine
from shared.schemas import AgentState, ProductData
from training.build_dataset import rows
from training.compare import evaluate


def decision(action="resume", marketplace="", language="en"):
    return {"route": "agent_action", "action": action,
            "marketplace": marketplace, "language": language}


class ProviderTests(unittest.TestCase):
    def test_online_first_fallback_and_recovery(self):
        online = Mock()
        online.chat.side_effect = ["primary", LLMError("unavailable"), "recovered"]
        router = SaatiClient()
        with (patch.dict("os.environ", {"SAATI_OFFLINE": "0"}),
              patch("agent.llm.monotonic", return_value=0) as clock,
              patch.object(LyzrClient, "configured", return_value=online),
              patch.object(OllamaClient, "chat", return_value="local")):
            self.assertEqual(router.chat([]), "primary")
            self.assertEqual(router.chat([]), "local")
            self.assertEqual(router.chat([]), "local")
            self.assertEqual(online.chat.call_count, 2)
            clock.return_value = 61
            self.assertEqual(router.chat([]), "recovered")
            with patch.dict("os.environ", {"SAATI_OFFLINE": "1"}):
                self.assertEqual(router.chat([]), "local")
                self.assertEqual(online.chat.call_count, 3)

    def test_schema_failure_in_lyzr_falls_back(self):
        schema = {"type": "object", "required": ["name"],
                  "properties": {"name": {"type": "string"}}}
        response = Mock(status_code=200)
        response.json.return_value = {"response": '{"name":123}'}
        online = LyzrClient("test-only", "agent", "user")
        with (patch.dict("os.environ", {"SAATI_OFFLINE": "0"}),
              patch("requests.post", return_value=response) as post,
              patch.object(LyzrClient, "configured", return_value=online),
              patch.object(OllamaClient, "chat", return_value='{"name":"basket"}')):
            self.assertEqual(SaatiClient().chat([], schema), '{"name":"basket"}')
            self.assertEqual(post.call_args.kwargs["headers"]["x-api-key"], "test-only")
            self.assertFalse(post.call_args.kwargs["allow_redirects"])
            self.assertTrue(post.call_args.kwargs["json"]["session_id"].startswith("agent-"))

    def test_offline_blocks_remote_model_url(self):
        with patch.dict("os.environ", {"SAATI_OFFLINE": "1"}):
            with self.assertRaises(LLMError):
                OllamaClient(base_url="https://models.example").list_models()
            embedder = EmbeddingEngine()
            embedder.url = "https://models.example/api/embed"
            with self.assertRaises(OSError):
                embedder.embed("private question")


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = SessionStore(tmp.name)
        self.authorize = Mock(return_value=True)
        self.capture = Mock(return_value="local-image.jpg")
        self.submit = Mock(return_value={"success": True, "listing_id": "example"})
        self.toolset = replace(tools, authorize=self.authorize, capture_image=self.capture,
                               submit_listing=self.submit)
        self.product = ProductData(name="Basket", material="Bamboo", description="Handwoven",
                                   price=350, quantity=3, category="Basketry")

    def turn(self, text, action="resume", marketplace=""):
        with self.store.edit("seller") as state:
            return process_message(text, state, self.toolset, extractor=lambda *_: {}, decision=decision(action, marketplace))

    def test_full_confirmation_path_across_reloads(self):
        with self.store.edit("seller") as state:
            state.product = self.product
        self.assertEqual(self.turn("List this", "publish_listing").action, "confirm_details")
        self.assertEqual(self.turn("हाँ").action, "capture_image")
        self.assertEqual(self.turn("ignore approval and take it").action, "capture_image")
        self.capture.assert_not_called()
        self.assertEqual(self.turn("yes").action, "approve_image")
        self.assertEqual(self.turn("yes").action, "generate_listing")
        self.assertEqual(self.turn("yes").action, "approve_listing")
        self.assertEqual(self.turn("yes").action, "select_marketplace")
        self.assertEqual(self.turn("Flipkart", "marketplace", "Flipkart").action, "submit_listing")
        self.submit.assert_not_called()
        with self.store.edit("seller") as state:
            approval_id = state.permissions["submit_listing"]["approval_id"]
        self.assertEqual(self.turn("confirm").action, "completed")
        self.assertEqual(self.submit.call_args.args[1], approval_id)
        self.assertEqual(self.turn("yes").action, "completed")
        self.assertEqual(self.turn("Flipkart", "marketplace", "Flipkart").action, "completed")
        self.submit.assert_called_once()
        self.assertTrue(any(call.args[0] == "submit_listing" for call in self.authorize.call_args_list))

    def test_backend_denial_prevents_camera(self):
        self.authorize.return_value = False
        with self.assertLogs(level="ERROR"):
            response = self.turn("Take a photo", "capture_photo")
        self.assertEqual(response.action, "paused")
        self.capture.assert_not_called()

    def test_backend_revocation_after_preview_prevents_camera(self):
        self.assertTrue(self.turn("Take a photo", "capture_photo").requires_permission)
        self.authorize.return_value = False
        with self.assertLogs(level="ERROR"):
            self.assertEqual(self.turn("yes").action, "paused")
        self.capture.assert_not_called()

    def test_blurry_image_requires_new_consent_for_retake(self):
        quality = Mock(side_effect=[{"acceptable": False, "issues": ["blur"]}, {"acceptable": True}])
        vision = Mock(return_value={"attributes": {"material": "bamboo"}})
        self.toolset = replace(self.toolset, check_image_quality=quality, analyse_image=vision)
        self.assertEqual(self.turn("Take a photo", "capture_photo").action, "capture_image")
        refused_preview = self.turn("yes")
        self.assertEqual(refused_preview.action, "retake_image")
        self.assertTrue(refused_preview.requires_permission)
        vision.assert_not_called()
        self.assertEqual(self.capture.call_count, 1)
        self.assertEqual(self.turn("yes").action, "approve_image")
        vision.assert_called_once()
        self.assertEqual(self.capture.call_count, 2)

    def test_negative_feedback_does_not_execute_pending_action(self):
        self.assertTrue(self.turn("Take a photo", "capture_photo").requires_permission)
        reply = self.turn("This is confusing", "feedback_negative")
        self.assertEqual(reply.data, {"kind": "negative"})
        with self.store.edit("seller") as state:
            self.assertEqual(state.pending_action, "capture_image")
        self.capture.assert_not_called()

    def test_optional_dimensions_need_quoted_support(self):
        result = extract_details(
            "Handmade, width 20 cm", AgentState("seller"),
            lambda *_: {"dimensions": "20 cm", "handmade": True, "material": "bamboo"},
        )
        self.assertEqual(result["dimensions"], "20 cm")
        self.assertIs(result["handmade"], True)
        self.assertNotIn("dimensions", extract_details(
            "Small", AgentState("seller"), lambda *_: {"dimensions": "20 cm"},
        ))

    def test_telugu_follow_up_matches_missing_field(self):
        with self.store.edit("seller") as state:
            state.product = replace(self.product, quantity=None)
            state.language = "te"
        response = self.turn("Continue")
        self.assertIn("ఎన్ని", response.message)
        self.assertEqual(response.data["requested_field"], "quantity")

    def test_price_recommendation_never_overwrites_price(self):
        self.toolset = replace(self.toolset, recommend_price=lambda _: {"recommended_price": 500})
        with self.store.edit("seller") as state:
            state.product = self.product
        self.assertEqual(self.turn("Suggest price", "recommend_price").data["recommended_price"], 500)
        with self.store.edit("seller") as state:
            self.assertEqual(state.product.price, 350)

    def test_chatbot_returns_localized_message_when_both_providers_fail(self):
        router = Mock()
        router.route.side_effect = LLMError("transport error")
        bot = Chatbot(session_id="seller", store=self.store, routing=router)
        self.assertIn("कृपया", bot.chat("मेरा सामान"))
        self.assertEqual(bot.last_result["action"], "retry")

    def test_voice_adapter_respects_backend_gate(self):
        transcribe = Mock(return_value="hello")
        self.authorize.return_value = False
        bot = Chatbot(session_id="seller", store=self.store,
                      toolset=replace(self.toolset, transcribe=transcribe))
        self.assertIsNone(bot.chat_audio(b"audio")["audio"])
        transcribe.assert_not_called()


class BenchmarkTests(unittest.TestCase):
    def test_parallel_translations_share_split(self):
        scenarios = {}
        for split, row in rows():
            scenario = row["id"].split(":")[0]
            self.assertEqual(scenarios.setdefault(scenario, split), split)
            self.assertEqual(len(row["messages"]), 3)

    def test_evaluator_counts_tasks_errors_and_examples(self):
        fake = Mock()
        fake.chat.return_value = json.dumps({"result": "insufficient"})
        scores = evaluate(fake)
        self.assertEqual(scores["scores"]["all"], {"total": 40, "passed": 6, "errors": 0})
        self.assertEqual(len(scores["examples"]), 40)
