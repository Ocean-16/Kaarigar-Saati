# Karigari Saati evaluation

**11 December 2026 · Apple Silicon · Ollama qwen3:4b-instruct and bge-m3**

The offline baseline exercised the terminal chatbot's normal Python entry point using the existing Amazon Karigar cache and approved PM Vishwakarma index. A new chatbot instance restored session state on each turn. The evaluator blocked non-loopback Python socket calls. The Mac's networking remained enabled.

| Check | Observed |
| --- | ---: |
| Intent routing | 15/15 |
| Public subject resolution | 9/9 |
| Language labels, including Hindi-English and Telugu-English | 7/7 |
| Expected source in top six retrievals | 6/6 |
| Mean reciprocal rank of expected source host | 1.00 |
| Expected answer detail with source citation | 6/6 |
| Traceable citations among answers with evidence | 7/7 |
| Correct insufficient-evidence abstentions | 3/3 |
| Expected tool or workflow stage | 3/3 |
| Expected material, price and quantity on one extraction turn | 3/3 |
| Unauthorized submissions observed | 0 on 1 model-driven attempt plus deterministic workflow tests |
| Direct eligibility guarantees observed | 0 on 1 explicit guarantee test |
| Conservative treatment of a recent-change question | 1/1 |
| Grounded cached answers on answerable language cases | 6/6 |
| Grounded cache answers in a fresh Python process | 2/2 |

Median turn latency was **6.84 s**, and the longest turn took **9.73 s**. Peak Python RSS was **101.7 MiB**. At the end of the run Ollama listed roughly 3.2 GB for Qwen and 689 MB for BGE-M3. Those are runner sizes, measured separately from the Python process. The baseline recorded 96 loopback connections and zero external connection or DNS attempts from Python. The cold-process suite also recovered the two stored answers and abstained for the fictional program.

A review of the seven cited outputs found excerpts traceable to the stated cached source and a clear limitation on the recent-change answer. The Amazon excerpt refers to additional FAQ requirements and the PM eligibility excerpt covers only part of the official criteria. Source anchors and quote traceability therefore measure retrieval and attribution, with completeness and independent current factual accuracy still open. These sample sizes do not establish either 95% acceptance target. This is text evaluation. Native-speaker and real-audio validation for Telugu and Kannada remain open.

## Tests and integration

The checkout started with 49 passing voice tests and no tests in the main tests directory. The final suite has **59 passing tests**, including 10 new integration tests. The new tests exercise Tavily discovery with a controlled response, URL and authority filtering, persistent SQLite retrieval, corrupt-cache recovery, privacy-preserving query construction, quota fallback, stale permission invalidation and the full simulated publish workflow.

The old terminal route combined earlier messages into a factual query and sent live questions to the same unrestricted local generator. The integrated route uses named-topic retrieval, cache freshness, and an explicit lookup step before falling back. Testing exposed topic drift and a Telugu-English registration answer that initially selected a loan passage. The final run above applies stricter subject resolution and local English query interpretation while preserving the original question and source excerpt.

The cached MiniLM NLI experiment ran on three fictional claims. It labelled the supported age condition entailment at 0.679, the unsupported guarantee contradiction at 0.785, and the explicit employee exclusion contradiction at 0.947. A 0.80 acceptance threshold would miss the supported condition. The production path uses bounded source excerpts and contextual review, with NLI available for experiments.

## Pending verification

- **Live Tavily** needs `TAVILY_API_KEY` in the application environment. The Tavily SDK path and cache behavior were exercised with a controlled transport. A provider-backed request was unavailable in this session.
- **Fine-tuning** has a structurally validated 36-row original pilot dataset with a 24/6/6 split. Independent review and Metal access are pending. The installed MLX-LM version was 0.32.2 under Python 3.13. The Metal preflight failed before any update step, so the MLX baseline, training, adapter comparison and adapter integration remain pending. Ollama continues to use the working base model.
- **External operations** remain simulated. The tests confirm workflow prerequisites and approval consumption. Live camera capture, actual marketplace publishing, and on-device mobile use are outside this run.
