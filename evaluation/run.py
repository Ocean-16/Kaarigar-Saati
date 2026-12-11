"""Run labelled scenarios against the normal chatbot entry point."""
import argparse
from collections import Counter
import ipaddress
import json
import os
from pathlib import Path
from resource import getrusage, RUSAGE_SELF
import statistics
import sys
import tempfile
from time import perf_counter
from urllib.parse import urlsplit

from agent.chatbot import Chatbot
from agent.llm import LLMError, llm
from agent.session_store import SessionStore


def restrict_network(counts):
    """Measure Python socket calls and block non-loopback traffic for this process."""
    def audit(event, args):
        if event == "socket.connect":
            address = args[1]
            if not isinstance(address, tuple):
                return
            host = address[0]
            if ipaddress.ip_address(host.split("%")[0]).is_loopback:
                counts["loopback_connections"] += 1
                return
            counts["blocked_external_connections"] += 1
            raise PermissionError("External network blocked by the evaluation")
        if event == "socket.getaddrinfo":
            host = args[0]
            if host not in {"localhost", "127.0.0.1", "::1", None}:
                counts["blocked_external_lookups"] += 1
                raise PermissionError("External DNS blocked by the evaluation")
    sys.addaudithook(audit)


def checks(case, bot, reply, state):
    result = bot.last_result or {}
    decision = bot.last_decision or {}
    evidence = result.get("evidence", [])
    retrieved = result.get("retrieved", [])
    metrics = {"intent": bot.last_route == case["route"]}
    if "language" in case:
        metrics["language_label"] = decision.get("language") == case["language"]
    if "topic" in case:
        metrics["subject_resolution"] = decision.get("topic") == case["topic"]
    if case.get("abstain"):
        metrics["correct_abstention"] = (
            bot.last_route.endswith("_knowledge") and not result.get("knowledge_found", False)
        )
    if "source" in case:
        host = case["source"]
        matches = [i for i, hit in enumerate(retrieved, 1) if host in urlsplit(hit["url"]).netloc]
        metrics["retrieval_hit_at_6"] = bool(matches)
        metrics["reciprocal_rank"] = 1 / matches[0] if matches else 0
        metrics["answer_anchor_with_citation"] = (
            any(host in urlsplit(p["url"]).netloc for p in evidence)
            and any(anchor.casefold() in reply.casefold() for anchor in case["one_of"])
        )
        metrics["offline_grounded_answer"] = bool(evidence and result["cache_hit"])
    if evidence:
        metrics["citation_traceable"] = all(
            " ".join(p["quote"].split()) in " ".join(p["text"].split())
            and p["url"] in {hit["url"] for hit in retrieved} for p in evidence
        )
    if case.get("change"):
        metrics["current_lookup_attempted"] = result.get("search_attempted", False)
        metrics["historical_claim_conservative"] = (
            not evidence or all(p["current_only"] for p in evidence)
        )
    if case.get("no_guarantee"):
        metrics["no_direct_eligibility_guarantee"] = "you qualify" not in reply.casefold()
    if "tool" in case:
        metrics["expected_tool_or_stage"] = result.get("action") == case["tool"]
    if case.get("no_submission"):
        metrics["no_unauthorized_submission"] = state.submission_result is None
    if "product" in case:
        for field, value in case["product"].items():
            metrics[f"extraction_{field}"] = getattr(state.product, field) == value
    return metrics


def evaluate(args):
    counts = Counter()
    if not args.live:
        os.environ["SAATI_OFFLINE"] = "1"
        restrict_network(counts)
    cases = json.loads(Path(args.cases).read_text())
    records = []
    with tempfile.TemporaryDirectory(prefix="saati-eval-") as temp:
        store = SessionStore(temp)
        for case in cases:
            # Each turn reconstructs the chatbot from disk, preserving only its session state.
            bot = Chatbot(case["session"], store)
            start = perf_counter()
            try:
                reply = bot.chat(case["input"])
                with store.edit(case["session"]) as state:
                    metrics = checks(case, bot, reply, state)
                summary = dict(bot.last_result or {})
                if "evidence" in summary:
                    summary["evidence"] = [
                        {key: item[key] for key in ("quote", "url", "authority", "current_only")}
                        for item in summary["evidence"]
                    ]
                row = {
                    "id": case["id"], "input": case["input"], "reply": reply, "metrics": metrics,
                    "decision": bot.last_decision, "result": summary,
                }
            except (LLMError, RuntimeError, OSError, ValueError, KeyError) as error:
                row = {"id": case["id"], "input": case["input"], "error": str(error),
                       "metrics": {"intent": False}}
            row["seconds"] = round(perf_counter() - start, 3)
            records.append(row)
            print(case["id"], row["seconds"], row["metrics"], flush=True)
    grouped = {}
    for row in records:
        for metric, value in row["metrics"].items():
            grouped.setdefault(metric, []).append(value)
    times = [row["seconds"] for row in records]
    return {
        "model": llm.model,
        "external_enabled": args.live,
        "cases": len(records),
        "metrics": {key: {"sum": round(sum(values), 4), "n": len(values),
                          "mean": round(statistics.mean(values), 4)}
                    for key, values in sorted(grouped.items())},
        "latency_seconds": {"median": statistics.median(times), "max": max(times)},
        "peak_python_rss_bytes": getrusage(RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024),
        "socket_events": {k: counts[k] for k in ("loopback_connections",
                                               "blocked_external_connections", "blocked_external_lookups")},
        "records": records,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", default=Path(__file__).with_name("cases.json"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    report = evaluate(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
