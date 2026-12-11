"""Score one or more providers on the same held-out multilingual cases."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
from time import monotonic

from agent.llm import LLMError, OllamaClient
from agent.llm import LyzrClient
from training.build_dataset import rows, SCHEMA


class LlamaCppClient(OllamaClient):
    """Loopback-only CPU baseline using the same GGUF as the Ollama tag."""

    def __init__(self, port=3137, *, structured=True):
        super().__init__(base_url=f"http://127.0.0.1:{port}", timeout=90)
        self.structured = structured

    def chat(self, messages, schema=None, temperature=0, think=False):
        payload = {"messages": messages, "temperature": temperature, "max_tokens": 220 if not self.structured else 64,
                   "chat_template_kwargs": {"enable_thinking": think}}
        if schema is not None and self.structured:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "saati_result", "schema": schema},
            }
        elif schema is not None:
            first, *rest = messages
            payload["messages"] = [{
                **first, "content": first["content"] + "\nReturn only JSON matching this schema: "
                + json.dumps(schema, ensure_ascii=False, separators=(",", ":")),
            }, *rest]
        reply = self._request("/v1/chat/completions", payload)
        try:
            choice = reply["choices"][0]
            content = choice["message"]["content"]
        except (IndexError, KeyError, TypeError) as exc:
            raise LLMError("Invalid llama.cpp response.") from exc
        if choice.get("finish_reason") != "stop" or not isinstance(content, str) or not content.strip():
            raise LLMError("Incomplete llama.cpp generation.")
        content = content.strip()
        lines = content.splitlines()
        if schema is not None and len(lines) >= 3 and lines[0] in ("```json", "```") and lines[-1] == "```":
            return "\n".join(lines[1:-1])
        return content


class MLXClient:
    def __init__(self, model_id, adapter):
        from mlx_lm import load
        self.model, self.tokenizer = load(model_id, adapter_path=adapter)

    def chat(self, messages, schema=None):
        from mlx_lm import generate
        from mlx_lm.sample_utils import make_sampler
        prompt = self.tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=False,
        )
        return generate(self.model, self.tokenizer, prompt=prompt, max_tokens=48,
                        sampler=make_sampler(temp=0))


def evaluate(client, *, pilot=False, smoke=False, previous=()):
    completed = {case["id"]: case for case in previous if case.get("error") is None}
    scores = defaultdict(lambda: {"passed": 0, "total": 0, "errors": 0})
    examples = []
    selected_tasks = set()
    for split, row in rows():
        if split != "test" or (pilot and row["language"] not in {"en", "hi"}):
            continue
        if smoke and (row["language"] != "en" or row["task"] in selected_tasks):
            continue
        selected_tasks.add(row["task"])
        expected = json.loads(row["messages"][-1]["content"])["result"]
        prior = completed.get(row["id"])
        if prior and prior["expected"] == expected:
            predicted, failure, seconds = prior["predicted"], None, prior["seconds"]
        else:
            started = monotonic()
            failure = None
            predicted = None
            try:
                result = json.loads(client.chat(row["messages"][:-1], schema=SCHEMA))
                if isinstance(result, dict) and set(result) == {"result"} and isinstance(result["result"], str):
                    predicted = result["result"]
                else:
                    failure = "invalid_output"
            except (ValueError, LLMError, RuntimeError):
                failure = "inference_or_parse_error"
            seconds = round(monotonic() - started, 3)
        passed = predicted is not None and predicted.strip().casefold() == expected.casefold()
        for tag in ("all", row["task"], row["language"]):
            scores[tag]["total"] += 1
            scores[tag]["passed"] += int(passed)
            scores[tag]["errors"] += int(failure is not None)
        examples.append({"id": row["id"], "expected": expected, "predicted": predicted,
                         "error": failure, "seconds": seconds})
    return {"scores": scores, "examples": examples}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--providers", nargs="+", choices=("base", "tuned", "lyzr", "ollama", "llama_cpp"), required=True)
    parser.add_argument("--ollama-model", default="qwen3:4b-instruct")
    parser.add_argument("--mlx-model", default="mlx-community/Qwen3-4B-Instruct-2507-4bit")
    parser.add_argument("--adapter")
    parser.add_argument("--llama-port", type=int, default=3137)
    size = parser.add_mutually_exclusive_group()
    size.add_argument("--pilot", action="store_true",
                      help="Evaluate 16 English and Hindi cases per provider.")
    size.add_argument("--smoke", action="store_true",
                      help="Evaluate four English cases, one per task, per provider.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", type=Path,
                        help="Reuse completed cases from this report for the same model and dataset.")
    args = parser.parse_args()
    if "tuned" in args.providers and not args.adapter:
        parser.error("--adapter is required for tuned")
    if "lyzr" in args.providers and os.getenv("SAATI_OFFLINE") == "1":
        parser.error("Turn off SAATI_OFFLINE to run an explicit Lyzr comparison.")
    if "lyzr" in args.providers and not LyzrClient.configured():
        parser.error("Configure LYZR_API_KEY, LYZR_AGENT_ID, and LYZR_USER_ID first.")

    prior_reports = json.loads(args.resume.read_text(encoding="utf-8")) if args.resume else {}
    reports = {}
    for name in dict.fromkeys(args.providers):
        if name == "ollama":
            client = OllamaClient(model=args.ollama_model)
            if not client.is_available():
                reports[name] = {"status": "model_unavailable", "model": args.ollama_model}
                continue
        elif name == "llama_cpp":
            client = LlamaCppClient(args.llama_port)
        elif name in {"base", "tuned"}:
            try:
                client = MLXClient(args.mlx_model, args.adapter if name == "tuned" else None)
            except (ImportError, OSError, RuntimeError, ValueError) as exc:
                reports[name] = {"status": "model_unavailable", "model": args.mlx_model,
                                 "error": type(exc).__name__}
                continue
        else:
            client = LyzrClient.configured()
        reports[name] = evaluate(
            client, pilot=args.pilot, smoke=args.smoke,
            previous=prior_reports.get(name, {}).get("examples", []),
        )
        reports[name]["subset"] = (
            "one English case per task" if args.smoke else "en+hi" if args.pilot else "all held-out"
        )
        if name in {"base", "tuned"}:
            reports[name]["model"] = args.mlx_model
        elif name == "ollama":
            reports[name]["model"] = args.ollama_model
        del client
    args.output.write_text(json.dumps(reports, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
