# Karigari Saati — Person 4 Handover

## Development status

Functional integration-ready prototype.

## Implemented components

- Lyzr online agent integration.
- Qwen3 local inference through Ollama.
- Automatic online/offline provider switching.
- Intelligent intent and tool selection.
- Stateful agentic workflows.
- Product capture and retake coordination.
- Product details and listing approval workflows.
- Tavily online knowledge discovery.
- Persistent knowledge caching.
- BGE-M3 embeddings and ChromaDB indexing.
- Hybrid retrieval and reranking.
- Factual auditing, citations and NLI checks.
- Reviewed-source offline recovery.
- Subject-aware search and bounded alternative queries.
- Human assistance escalation state.

## Setup

Use the existing Python environment or install dependencies:

    python3 -m pip install -r requirements.txt
    python3 -m pip install -r backend/requirements.txt
    python3 -m pip install python-dotenv torch transformers

Install Ollama and obtain these models:

    ollama pull qwen3:4b-instruct
    ollama pull bge-m3

Configure your own authorized Lyzr and Tavily credentials.
Load environment variables before importing agent modules.

Environment variables:

- LYZR_API_KEY
- LYZR_AGENT_ID
- LYZR_USER_ID
- TAVILY_API_KEY
- SAATI_OFFLINE=1 for forced offline operation.
- SAATI_OFFLINE_EXCERPTS=1 for optional English
  source-reference recovery.

Credentials are not intentionally included in this delivery.

## Main integration files

- agent/chatbot.py: Chatbot entry point.
- agent/llm.py: Online and offline model clients.
- agent/orchestrator.py: Workflow coordination.
- agent/tools.py: External tool callbacks.
- shared/schemas.py: Shared data contracts.
- backend/agent_adapter.py: Backend integration.
- backend/api.py: Demo API.
- rag/hybrid_engine.py: Knowledge-answer pipeline.
- rag/web_search.py: Online knowledge acquisition.
- rag/response_guard.py: Factual verification.

## Person 2 integration

Use the existing conversation API and session handling.

Endpoints:

- POST /sessions
- POST /conversation
- POST /images
- POST /conversation/photo
- POST /assistance

Camera capture and retake directives must be handled
by the Android application with native permission
checks and explicit user interaction.

Preserve the camera request ID when uploading photos.

## Person 3 integration

Connect real implementations through AgentTools:

- check_image_quality
- analyse_image
- recommend_price
- prepare_payload
- submit_listing

Do not replace confirmed artisan prices automatically.
Require explicit approval for listing submission.

Marketplace submission currently remains simulated.
Real publication requires authorized seller access,
production security and separate status verification.

## Person 1 integration

Connect speech recognition and text-to-speech to the
existing conversation interface. Preserve the selected
language throughout the interaction.

## Confirmed test results

Test date: 12 December 2026.

- Full regression suite: 45/45 passed.
- RAG regression suite: 28/28 passed.
- Tool workflow simulation: 4/4 passed.
- Provider switching: 3/3 passed.
- Initial intelligent routing: 4/4 passed.
- English, Hindi and Telugu generation: 3/3 passed.
- Reviewed knowledge indexing: 11/11 chunks.
- Offline reference recovery: passed simulated failure.
- Online discovery demonstrated across multiple topics.

## Known limitations

- Offline conversational RAG returned verified answers
  for 2 of 4 evaluation questions.
- Offline source-reference recovery is not a verified
  conversational answer and can contain lengthy excerpts.
- Amazon Karigar answer verification failed in testing.
- Flipkart returned a verified partial answer.
- ONDC retrieval passed; final answer quality is untested.
- Unfamiliar-topic online discovery remains restricted.
- Full multilingual RAG and voice testing is pending.
- Actual camera, image analysis, pricing and marketplace
  publication depend on teammate integration.
- Demo authentication is not production-grade.
- Human assistance escalation does not guarantee that
  a human has been contacted.
- No model fine-tuning is required for this prototype.

## Reproduce regression tests

    SAATI_OFFLINE=1 HF_HUB_OFFLINE=1 python3 -m unittest discover -s tests -q

## Delivery notes

Runtime databases, downloaded models, logs, private
configuration and temporary backups are excluded.

The reviewed PIB knowledge document is included if
present. Rebuild its vector index after installation.

See README.md and README_UPDATE.md for earlier
workflow contracts. This handover supersedes their
incremental installation instructions.
