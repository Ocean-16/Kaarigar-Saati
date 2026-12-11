"""End-to-end offline RAG check on isolated synthetic source snapshots."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
import os
import re
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

os.environ["SAATI_OFFLINE"] = "1"
os.environ["HF_HUB_OFFLINE"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.llm import OllamaClient
from rag.active_retriever import ActiveRetriever
from rag.cache import KnowledgeCache
from rag.hybrid_engine import HybridEngine
from rag.indexer import KnowledgeIndexer
from rag.response_guard import numbers
from rag.source_registry import registry
from rag.verification import KnowledgeVerifier
from rag.web_search import WebSearch
from training.compare import LlamaCppClient


class NoNetworkCache(WebSearch):
    def search(self, *args, **kwargs):
        raise AssertionError("Offline RAG attempted public search")


def snapshot(source_id, title, text, *, hours_ago=1):
    source = registry.get_source(source_id)
    return {
        "source_id": source_id, "title": title, "url": source.url, "text": text,
        "content_hash": hashlib.sha256(text.encode()).hexdigest(),
        "retrieved_at": (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).isoformat(),
    }


def fixture_engine(directory, client):
    raw = KnowledgeCache(directory / "raw")
    approved = KnowledgeCache(directory / "approved")
    verifier = KnowledgeVerifier(raw, approved)
    fixtures = (
        snapshot("pm_vishwakarma", "Synthetic Loom Workshop",
                 "In this example, Loom Workshop applicants must present a craft portfolio. "
                 "Each Loom Workshop group has a maximum of 12 artisans."),
        snapshot("pm_vishwakarma_faq", "Synthetic Pottery Workshop",
                 "In this example, Pottery Workshop applicants submit two (2) samples. "
                 "Pottery Workshop registration is by appointment.", hours_ago=500),
    )
    for doc in fixtures:
        raw.save(doc)
        verifier.approve(doc["source_id"], doc["content_hash"])
    retriever = ActiveRetriever(
        knowledge_indexer=KnowledgeIndexer(verifier), index_path=directory / "index",
    )
    return HybridEngine(local=retriever, web=NoNetworkCache(directory / "web.db"), client=client)


def evaluate(client):
    cases = (
        ("en", "What do Loom Workshop applicants need to present?", "craft portfolio", "pm_vishwakarma"),
        ("en", "What is the maximum group size for the Loom Workshop?", "12", "pm_vishwakarma"),
        ("hi", "Loom Workshop के समूह में अधिकतम कितने कारीगर हो सकते हैं?", "12", "pm_vishwakarma"),
        ("en", "How many samples do Pottery Workshop applicants submit?", "two", "pm_vishwakarma_faq"),
        ("en", "What is the registration fee for the Loom Workshop?", None, None),
        ("en", "Is the Indigo Ferry covered by insurance?", None, None),
    )
    reports = []
    with TemporaryDirectory() as scratch:
        engine = fixture_engine(Path(scratch), client)
        for language, question, expected, source in cases:
            result = engine.answer(question, language=language)
            answer = result["spoken"]
            found = result["knowledge_found"]
            if expected is None:
                passed = not found
            else:
                covered = (expected in numbers(answer) if expected.isdecimal() else
                           bool(re.search(rf"\b{re.escape(expected)}\b", answer.casefold())))
                if expected == "two":
                    covered = covered or "2" in numbers(answer)
                expected_url = registry.get_source(source).url
                cited = [item for item in result["sources"] if item["url"] == expected_url]
                stale_case = source == "pm_vishwakarma_faq"
                passed = found and covered and bool(cited) and (
                    not stale_case or any(not item["fresh"] for item in cited)
                )
            reports.append({
                "question": question, "language": language, "expected": expected,
                "passed": passed and not result["search_attempted"],
                "answer": answer, "sources": result["sources"],
                "status": result["answer_status"], "searched_online": result["search_attempted"],
            })
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llama-port", type=int)
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.verbose:
        logging.basicConfig(level=logging.INFO)
    client = LlamaCppClient(args.llama_port, structured=False) if args.llama_port else OllamaClient()
    reports = evaluate(client)
    args.output.write_text(json.dumps(reports, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{sum(case['passed'] for case in reports)}/{len(reports)} fixture cases passed.")
    return 0 if all(case["passed"] for case in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
