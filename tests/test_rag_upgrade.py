"""Offline structural/regression tests. No actual LLM, model weights or API calls."""
import hashlib
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from agent.llm import OllamaClient, LLMError
from rag.active_retriever import ActiveRetriever
from rag.hybrid_engine import HybridEngine, is_fresh
from rag.response_guard import ResponseGuard, answer_units
from rag.router import IntelligentRouter
from rag.topics import public_query
from rag.web_search import WebSearch

NOW = datetime.now(timezone.utc).isoformat()
OLD = (datetime.now(timezone.utc) - timedelta(days=365)).isoformat()
URL_A = 'https://www.pib.gov.in/PressNoteDetails.aspx?NoteId=100'
URL_B = 'https://www.pib.gov.in/PressNoteDetails.aspx?NoteId=101'

class ScriptedClient:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
    def generate_json(self, prompt, user_message, schema):
        self.calls.append(json.loads(user_message))
        if not self.replies:
            raise AssertionError('Unexpected model call')
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

class MissingEmbedder:
    model = 'test'
    def embed_batch(self, texts):
        raise OSError("synthetic embedding unavailable")

    def embed(self, query):
        raise OSError('synthetic embedding unavailable')

class FakeNLI:
    def __init__(self, scores):
        self.scores = scores
    def verify(self, evidence, claim):
        return {'scores': self.scores}

class LocalEmpty:
    def retrieve(self, *args, **kwargs):
        return {'matches': [], 'skipped': []}


def draft(answer, ids, status='complete'):
    return {'answer': answer, 'sentence_ids': ids, 'status': status, 'current_only': True}


def audited(answer, ids):
    return {'verdict': 'PASS', 'issues': [], 'checks': [
        {'unit': i, 'claim': unit, 'sentence_ids': ids}
        for i, unit in enumerate(answer_units(answer), 1)]}


def guard(client, nli=None, strict=False):
    g = ResponseGuard(client, nli=nli, require_nli=strict)
    # Tests never load a real model or access the Hugging Face cache.
    g.nli_checked = True
    return g


def fixture(url, text, timestamp=NOW):
    return {'url': url, 'title': 'Example programme', 'text': text,
            'similarity': .8, 'retrieved_at': timestamp, 'published_date': None,
            'authority': 'announcement', 'fresh': timestamp == NOW,
            'content_hash': hashlib.sha256(text.encode()).hexdigest()}

class OfflineEngine(HybridEngine):
    """Inject source snapshots, while exercising real generation/audit logic."""
    def __init__(self, client, passages, **kwargs):
        super().__init__(local=LocalEmpty(), client=client, guard=guard(client), **kwargs)
        self.passages = passages
    def get_source_context(self, passage):
        return passage['text']
    def retrieve(self, *args, **kwargs):
        return self.passages

class TestGeneration(unittest.TestCase):
    def test_llm_rejects_truncated_json(self):
        c = OllamaClient()
        c._request = lambda *a: {'done': True, 'done_reason': 'length', 'message': {'content': '{}'}}
        with self.assertRaises(LLMError):
            c.chat([])
    def test_llm_accepts_normal_completion(self):
        c = OllamaClient()
        c._request = lambda *a: {'done': True, 'done_reason': 'stop', 'message': {'content': '{}'}}
        self.assertEqual(c.chat([]), '{}')
    def test_structural_checks(self):
        evidence = {1: {'text': 'Applicants must be adults.', 'source': 1}}
        for bad in (draft('Applicants must be adults', [1]), draft('Adults qualify.', [2]),
                    draft('See sentence 1.', [1]), draft('Adults qualify.', [True])):
            self.assertIsNotNone(HybridEngine._validate_candidate(bad, evidence))
        self.assertIsNone(HybridEngine._validate_candidate(draft('Applicants must be adults.', [1]), evidence))
    def test_unsupported_number_rejected_without_audit(self):
        g = guard(ScriptedClient([]))
        result = g.audit_grounded('What is required?', 'The fee is 500 rupees.',
            {1: {'text': 'Applicants must be adults.', 'source': 1}}, [1], status='complete', current_only=True)
        self.assertFalse(result['passed'])
    def test_number_in_question_is_not_factual_evidence(self):
        model = ScriptedClient([])
        result = guard(model).audit_grounded(
            "Does this cost 200 rupees?", "This costs 200 rupees.",
            {1: {"text": "The registration portal is online."}}, [1],
            status="complete", current_only=True,
        )
        self.assertFalse(result["passed"])
        self.assertEqual(model.calls, [])

    def test_audit_must_cover_every_unit(self):
        answer = 'Applicants must be adults. Approval is guaranteed.'
        c = ScriptedClient([audited('Applicants must be adults.', [1])])
        g = guard(c)
        result = g.audit_grounded('What is required?', answer,
            {1: {'text': 'Applicants must be adults.', 'source': 1}}, [1], status='complete', current_only=True)
        self.assertFalse(result['passed'])
    def test_audit_cannot_cite_unselected_evidence(self):
        c = ScriptedClient([audited('Applicants must be adults.', [2])])
        r = guard(c).audit_grounded('What is required?', 'Applicants must be adults.',
            {1: {'text': 'Applicants must be adults.', 'source': 1}, 2: {'text': 'Other.', 'source': 1}},
            [1], status='complete', current_only=True)
        self.assertFalse(r['passed'])
    def test_optional_nli_contradiction_veto(self):
        answer = 'Applicants below the age threshold are eligible.'
        c = ScriptedClient([audited(answer, [1])])
        g = guard(c, FakeNLI({'contradiction': .99, 'neutral': .005, 'entailment': .005}))
        r = g.audit_grounded('Who is eligible?', answer,
            {1: {'text': 'Only adults are eligible.', 'source': 1}}, [1], status='complete', current_only=True)
        self.assertFalse(r['passed'])
    def test_strict_nli_missing_fails_closed(self):
        answer = 'Applicants must be adults.'
        g = guard(ScriptedClient([audited(answer, [1])]), strict=True)
        self.assertFalse(g.audit_grounded('What is required?', answer,
            {1: {'text': answer, 'source': 1}}, [1], status='complete', current_only=True)['passed'])
    def test_strict_nli_supported(self):
        answer = 'Applicants must be adults.'
        g = guard(ScriptedClient([audited(answer, [1])]), FakeNLI({'entailment': .99, 'neutral': .005, 'contradiction': .005}), strict=True)
        self.assertTrue(g.audit_grounded('What is required?', answer,
            {1: {'text': answer, 'source': 1}}, [1], status='complete', current_only=True)['passed'])
    def test_audit_rejection_retries_then_rejects(self):
        answer = 'Approval is guaranteed.'
        fail = {'verdict': 'FAIL', 'issues': ['No guarantee'], 'checks': []}
        c = ScriptedClient([draft(answer, [1]), fail, draft(answer, [1]), fail])
        engine = OfflineEngine(c, [fixture(URL_A, 'Approval requires review.')])
        with patch('rag.reranker.evidence_reranker.rerank', side_effect=ImportError):
            self.assertIsNone(engine.select('Is approval guaranteed?', '', False, engine.passages))
        self.assertEqual(len(c.calls), 4)
    def test_confident_abstention_does_not_retry(self):
        client = ScriptedClient([draft("", [], status="insufficient")])
        engine = OfflineEngine(client, [fixture(URL_A, "Applicants register online.")])
        result = engine.answer("What registration fee do applicants pay?")
        self.assertFalse(result["knowledge_found"])
        self.assertEqual(len(client.calls), 1)

    def test_retry_repairs_incomplete_answer(self):
        answer = 'Approval requires review.'
        c = ScriptedClient([draft('Approval requires rev', [1]), draft(answer, [1]), audited(answer, [1])])
        engine = OfflineEngine(c, [fixture(URL_A, answer)])
        with patch('rag.reranker.evidence_reranker.rerank', side_effect=ImportError):
            r = engine.select('Does approval require review?', '', False, engine.passages)
        self.assertEqual(r['response_text'], answer)
        self.assertIn('previous_validation_error', c.calls[1])
    def test_multisource_answer_keeps_both_citations(self):
        a, b = 'Applicants must be adults.', 'Applicants must submit an application.'
        answer = a + ' ' + b
        c = ScriptedClient([draft(answer, [1, 2]), {'verdict':'PASS','issues':[], 'checks':[
            {'unit': 1, 'claim': a, 'sentence_ids': [1]}, {'unit': 2, 'claim': b, 'sentence_ids': [2]}]}])
        engine = OfflineEngine(c, [fixture(URL_A, a), fixture(URL_B, b)])
        with patch.dict(os.environ, {'SAATI_OFFLINE': '1'}), patch('rag.reranker.evidence_reranker.rerank', side_effect=ImportError):
            r = engine.answer('What must applicants do?', topic='Unknown subject')
        self.assertTrue(r['knowledge_found'])
        self.assertEqual({s['url'] for s in r['sources']}, {URL_A, URL_B})
        self.assertEqual(r['spoken'], answer)
        self.assertIn(URL_B, r['answer'])
        self.assertFalse(r['search_attempted'])
    def test_stale_answer_warns_and_does_not_search_offline(self):
        a = 'Applicants must be adults.'
        c = ScriptedClient([draft(a, [1]), audited(a, [1])])
        engine = OfflineEngine(c, [fixture(URL_A, a, OLD)])
        with patch.dict(os.environ, {'SAATI_OFFLINE':'1'}), patch('rag.reranker.evidence_reranker.rerank', side_effect=ImportError):
            result = engine.answer('What must applicants do?', topic='PM Vishwakarma', live=True)
        self.assertTrue(result['knowledge_found'])
        self.assertFalse(result['live_verified'])
        self.assertFalse(result['search_attempted'])
        self.assertIn("couldn't verify", result['spoken'])

class TestRetrieval(unittest.TestCase):
    def test_old_web_cache_and_no_embeddings(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = WebSearch(Path(tmp)/'web.db', embedder=MissingEmbedder())
            text = 'Applicants need a pottery registration certificate.'
            with cache.connection() as db:
                db.execute('INSERT INTO web_documents VALUES (?,?,?,?,?,?,?,?)',
                    (URL_A, 'Example pottery programme', text, hashlib.sha256(text.encode()).hexdigest(), OLD, None, '[]', 'test'))
            hits = cache.retrieve('pottery certificate')
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]['similarity'], -1.0)
            self.assertFalse(is_fresh(hits[0]['retrieved_at'], 72))
            engine = HybridEngine(local=LocalEmpty(), web=cache)
            self.assertEqual(engine.get_source_context(hits[0]), text)
            self.assertIsNone(engine.get_source_context({**hits[0], 'content_hash': 'bad'}))
    def test_offline_answer_round_trip_after_cache_restart(self):
        text = "Applicants need a pottery registration certificate."
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"SAATI_OFFLINE": "1"}):
            path = Path(tmp) / "web.db"
            writer = WebSearch(path, embedder=MissingEmbedder())
            writer.save_document({"url": URL_A, "title": "Example pottery programme", "raw_content": text})
            reader = WebSearch(path, embedder=MissingEmbedder())
            client = ScriptedClient([draft(text, [1]), audited(text, [1])])
            engine = HybridEngine(local=LocalEmpty(), web=reader, client=client, guard=guard(client))
            with patch.object(reader, "search", side_effect=AssertionError("Offline network call")):
                answer = engine.answer("What pottery registration certificate do applicants need?")
            self.assertTrue(answer["knowledge_found"])
            self.assertTrue(answer["cache_hit"])
            self.assertFalse(answer["search_attempted"])
            self.assertEqual(answer["sources"][0]["url"], URL_A)

    def test_implicit_refresh_is_bounded_live_requests_still_refresh(self):
        web = unittest.mock.Mock()
        web.search.return_value = []
        client = ScriptedClient([])
        engine = OfflineEngine(client, [], web=web)
        with patch.dict("os.environ", {"SAATI_OFFLINE": "0"}):
            first = engine.answer("What is the fee?", topic="Amazon Karigar")
            self.assertEqual(web.search.call_count, 2)
            second = engine.answer("What is the fee?", topic="Amazon Karigar")
            self.assertEqual(web.search.call_count, 2)
            live = engine.answer("What is the latest fee?", topic="Amazon Karigar", live=True)
        self.assertTrue(first["search_attempted"])
        self.assertFalse(second["search_attempted"])
        self.assertTrue(live["search_attempted"])
        self.assertEqual(web.search.call_count, 4)
        self.assertNotIn("What is the fee?", str(web.search.call_args_list))

    def test_cache_tampered_hash_is_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = WebSearch(Path(tmp)/'web.db', embedder=MissingEmbedder())
            with cache.connection() as db:
                db.execute('INSERT INTO web_documents VALUES (?,?,?,?,?,?,?,?)', (URL_A,'Example','Pottery certificate','bad',NOW,None,'[]','test'))
            self.assertEqual(cache.retrieve('pottery'), [])
    def test_long_web_paragraph_not_dropped(self):
        text = ' '.join(['pottery']*600)
        self.assertTrue(WebSearch.chunk_content(text))
    def test_reviewed_lexical_retrieval_without_index(self):
        text = 'A pottery registration certificate is required.'
        doc = {'source_id':'pm_vishwakarma_pib', 'title':'Example', 'url':URL_A, 'text':text,
               'content_hash':hashlib.sha256(text.encode()).hexdigest(), 'retrieved_at':NOW}
        class Verifier:
            def get_approved(self, sid):
                return doc if sid == doc['source_id'] else None
        class Indexer:
            verifier = Verifier()
            def collection_name(self, document): return 'none'
        with patch.dict('sys.modules', {'chromadb': None}):
            r = ActiveRetriever(knowledge_indexer=Indexer())
        r.client = None
        r._client_initialized = True
        hits = r.retrieve('pottery certificate')['matches']
        self.assertTrue(hits)
        self.assertEqual(hits[0]['structured_text'], text)
    def test_dense_candidate_cannot_override_reviewed_text(self):
        text = "A pottery registration certificate is required."
        digest = hashlib.sha256(text.encode()).hexdigest()
        source = "pm_vishwakarma_pib"
        doc = {"source_id": source, "title": "Demo", "url": URL_A,
               "text": text, "content_hash": digest, "retrieved_at": NOW}
        indexer = unittest.mock.Mock()
        indexer.verifier.get_approved.return_value = doc
        indexer.collection_name.return_value = "approved"
        retriever = ActiveRetriever(knowledge_indexer=indexer)
        retriever._client_initialized = True
        retriever.client = unittest.mock.Mock()
        retriever.client.list_collections.return_value = ["approved"]
        collection = retriever.client.get_collection.return_value
        collection.count.return_value = 1
        collection.query.return_value = {
            "documents": [[text]], "metadatas": [[{"chunk_index": 0, "content_hash": digest}]],
            "distances": [[0.1]],
        }
        with patch("rag.active_retriever.embedding_engine.embed", return_value=[1.0]):
            semantic = retriever.retrieve("ceramics permit", source_ids={source})["matches"]
            self.assertEqual(semantic[0]["structured_text"], text)
            collection.query.return_value["documents"] = [["Anyone qualifies without a certificate."]]
            self.assertEqual(retriever.retrieve("ceramics permit", source_ids={source})["matches"], [])
            lexical = retriever.retrieve("pottery certificate", source_ids={source})["matches"]
            self.assertEqual(lexical[0]["structured_text"], text)

    def test_large_source_context_not_rejected(self):
        text = ' '.join(['Pottery registration is available.'] * 800)
        with tempfile.TemporaryDirectory() as tmp:
            cache = WebSearch(Path(tmp)/'web.db', embedder=MissingEmbedder())
            h = fixture(URL_A,text)
            with cache.connection() as db:
                db.execute('INSERT INTO web_documents VALUES (?,?,?,?,?,?,?,?)', (URL_A,'Example',text,h['content_hash'],NOW,None,'[]','test'))
            self.assertEqual(HybridEngine(local=LocalEmpty(),web=cache).get_source_context(h), text)

class TestRouting(unittest.TestCase):
    def model_reply(self, topic, follow=False):
        return {'route':'local_knowledge','topic':topic,'facet':'requirements','follow_up':follow,'language':'en','action':'details','marketplace':''}
    def test_unknown_subject_is_local_only(self):
        router = IntelligentRouter(ScriptedClient([self.model_reply('Pottery Board')]))
        r = router.route('What are Pottery Board requirements?')
        self.assertEqual(r['topic'], 'Pottery Board')
        self.assertIsNone(public_query(r['topic'],r['facet']))
    def test_fabricated_subject_not_accepted(self):
        router = IntelligentRouter(ScriptedClient([self.model_reply('Fake Board')]))
        self.assertEqual(router.route('What are the rules?')['topic'], '')
    def test_followup_keeps_unknown_subject(self):
        router = IntelligentRouter(ScriptedClient([self.model_reply('', True)]))
        r = router.route('What about documents?', subject='Pottery Board', marketplace='Flipkart')
        self.assertEqual(r['topic'],'Pottery Board')
        self.assertIn('Pottery Board',r['retrieval_query'])
    def test_document_fragment_with_no_marketplace_requests_clarification(self):
        decision = IntelligentRouter(ScriptedClient([])).route('docs?')
        self.assertEqual(decision['route'], 'local_knowledge')
        self.assertTrue(decision['ambiguous'])
        self.assertEqual(decision['topic'], '')
    def test_document_upload_followup_keeps_marketplace_without_model_flag(self):
        for subject in ('Amazon Karigar', ''):
            with self.subTest(subject=subject):
                router = IntelligentRouter(ScriptedClient([self.model_reply('them')]))
                result = router.route('Where do I upload them?', subject=subject, marketplace='Flipkart')
                expected = subject or 'Flipkart'
                self.assertEqual(result['topic'], expected)
                self.assertTrue(result['follow_up'])
                self.assertEqual(result['retrieval_query'], f'{expected}: Where do I upload them?')
        router = IntelligentRouter(ScriptedClient([self.model_reply('Pottery Board')]))
        result = router.route('Where do I submit the documents for the Pottery Board?', marketplace='Flipkart')
        self.assertEqual(result['topic'], 'Pottery Board')
    def test_comparison_is_not_forced_to_single_topic(self):
        router = IntelligentRouter(ScriptedClient([self.model_reply('Amazon Karigar')]))
        r = router.route('Compare Amazon Karigar and Flipkart requirements')
        self.assertEqual(r['topic'],'')
        self.assertFalse(r['ambiguous'])
        self.assertEqual(set(r['topics']), {'Amazon Karigar','Flipkart'})
    def test_known_outbound_never_includes_private_question(self):
        r = public_query('Amazon Karigar','requirements')
        self.assertEqual(r,'Amazon Karigar official eligibility registration requirements and exceptions India')

if __name__ == '__main__':
    unittest.main()
