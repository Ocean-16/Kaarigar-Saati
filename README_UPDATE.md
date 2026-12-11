# Kaarigar-Saati Person 4 intelligence overlay

This update builds on the latest uploaded `ezyZip (2).zip`, with known installer
hashes for the original `Saati_RAG_Upgrade.zip`, the earlier Person 4 overlay,
and the original repository snapshot at `bec56f021551551fc089fa6be7993db3eef17778`.
Keep your existing application and knowledge stores. The bundle contains source,
tests and a synthetic training dataset.

## Install and verify

Run this from the extracted bundle using Python 3.11 or later. Set the project
path to your existing checkout.

```sh
python apply_update.py --project /Applications/Kaarigar-Saati
python apply_update.py --project /Applications/Kaarigar-Saati --apply
```

The first command previews changes. The second checks source hashes and creates
a backup outside the checkout. Both the original and previously upgraded file
versions are accepted. Reconcile any diverged files in your checkout before
re-running. Use your existing virtual environment.

```sh
cd /Applications/Kaarigar-Saati
python -m pip install beautifulsoup4 requests jsonschema
SAATI_OFFLINE=1 HF_HUB_OFFLINE=1 python -m unittest discover -s tests -v
python tests/saati_local_eval.py
python tests/saati_fixture_eval.py --output offline-rag.json
```

The unit suite uses temporary databases, controlled evidence and scripted model
outputs. `saati_local_eval.py` uses your installed Ollama model and existing
knowledge. `saati_fixture_eval.py` uses isolated synthetic reviewed documents
to check citations, stale source handling, and abstention with real model inference.
Review each answer against its citations. Answer counts measure coverage.
Add `--strict-nli` to require entailment from installed local NLI weights.

## Configure providers

Configure these server-side environment variables before starting Saati.

| Variable | Value |
| --- | --- |
| `LYZR_API_KEY` | Lyzr Studio API key |
| `LYZR_AGENT_ID` | Studio agent ID for inference |
| `LYZR_USER_ID` | Studio inference user identifier, as configured in Lyzr |
| `SAATI_MODEL` | Existing Ollama Qwen3 tag, default `qwen3:4b-instruct` |
| `OLLAMA_URL` | Default `http://localhost:11434` |
| `TAVILY_API_KEY` | Optional public-source search. Install `tavily-python` if used. |

When all three Lyzr fields are set, Lyzr is tried first. Configure a Studio agent
that honors JSON requests and has side-effecting tools disabled. The request uses
a fresh Lyzr session and explicitly supplies the context relevant to each model call.
Saati may transmit artisan messages, limited conversation context, product details
and retrieved evidence to that agent when online inference is enabled. Keep the
key in your server's secret store. Give the backend only the data it is permitted
to send to Lyzr.

Transport failures or malformed structured replies switch inference to Ollama.
Lyzr becomes eligible again after a 60-second cooldown. Set `SAATI_OFFLINE=1`
to skip Lyzr and Tavily and restrict Ollama generation and embeddings to loopback.
The embedded tools are independently controlled by the application backend.

Run a single live inference with your credentials before spending credits on the
comparison suite. In the project virtual environment, after setting the variables:

```sh
python -c 'from agent.providers import LyzrClient; print(LyzrClient.configured().chat([{"role":"user","content":"Reply with READY"}]))'
```

## Person 2 backend integration

The included `backend/` is based on the `nikki` branch at
`a2ce2c8684116a18ca055db2d074e605f750b9b3`. The installer also accepts that checkout.
The mobile frontend remains separate.

```sh
python -m pip install -r backend/requirements.txt httpx
SAATI_OFFLINE=1 python -m unittest backend.test_workflow backend.test_agent_integration -v
```

`POST /conversation` uses the agent and persists conversation state in the
authenticated backend session. To submit a photo for agent review, upload it
using `POST /images`, then send its ID to `POST /conversation/photo` using the
same bearer token. The agent verifies ownership and JPEG dimensions, and asks
for image approval before continuing. The approved listing snapshot and receipt
are recorded atomically in SQLite. The marketplace receipt is simulated. This
branch has no speech provider, semantic vision model, or market-price feed.

## Connect other application adapters

The callable surface is `Chatbot.chat(text)` or `Chatbot.chat_audio(audio)`.
`Chatbot.last_result` exposes proposed actions, previews, permission requirements
and retrieval evidence. Use an authenticated, server-chosen session ID. An existing
Person 2 store can be supplied as `store=`; it must implement the `AgentStorage.edit`
context-manager protocol in `shared/schemas.py`. The bundle includes the existing
transactional SQLite implementation for local use.

Construct an `AgentTools` instance with the team's adapters. Bind `authorize(action,
session_id, context, approval_id)` to the authenticated backend request identity.
It must return literal `True` for allowed actions. For workflow proposals it
receives `approval_id=None`. For execution of a confirmed step it receives the
approval ID and must recheck the authenticated identity and current context.
The agent checks access before calling real voice, capture, vision, pricing,
marketplace preparation or submission adapters. The camera and submission paths also require explicit user consent
bound to the previewed state. The backend should authorize each protected
operation itself. Treat submission's `approval_id` as an idempotency key so that
retries after a transport or storage failure return the existing listing.

The default adapters simulate image capture and marketplace submission. Real
capture should return a backend-authorized image path or identifier. Vision
outputs inform image review. Price suggestions remain separate from the product's
chosen price. Price is included in the details confirmation. Listing preview
approval, marketplace choice and final submission approval are separate steps.
The backend should render structured preview data before collecting confirmation.

Local reviewed documents and cached web passages are rechecked for authority
and content integrity. The engine prefers fresh relevant evidence and flags
stale or unconfirmed facts. A newly fetched result proves retrieval, while rule
currency still depends on the source. The factual generator must pass a per-claim
audit, with optional local NLI for independent entailment. Real-world model accuracy claims
are outside the scope of these structural tests.

## Train and compare Qwen3

The dataset has 140 synthetic examples in English, Hindi, Telugu, Kannada and
two code-switched variants. Translated variants stay in the same split. There are
80 training, 20 validation and 40 held-out examples across 28 scenarios. This is a pilot dataset for
running and checking the pipeline. Add native-speaker review and more independent
scenarios before using it to select a production model.

From the repository root on an Apple Silicon Mac:

```sh
python -m pip install mlx-lm
python -m training.finetune --adapter-path ./saati-qwen3-adapter
python -m training.compare --providers base tuned lyzr \
  --adapter ./saati-qwen3-adapter --output ./saati-comparison.json
```

The base and tuned MLX runs use the same model checkpoint. Add `ollama` to
`--providers` for a separate deployed-model diagnostic. Lyzr evaluation uses
40 inference requests. The comparison reports exact structured task accuracy
by capability and language, plus per-example failures and latency. The
held-out factual tasks measure answerability from supplied text. Keep the
production RAG citation review in `tests/saati_local_eval.py` as a separate check.

`training/reports/` contains measured results from the deployed Qwen3 4B Instruct
2507 Q4_K_M weights run locally through llama.cpp. Use these as a separate
CPU diagnostic. For a controlled base-versus-tuned comparison, the MLX calls
above use the same base weights and quantization.

The included `training/pilot_adapter/` contains a one-step adapter for
`mlx-community/Qwen3-0.6B-4bit`. The adapter is for an MLX-LM training smoke check.
It is separate from the production Ollama Qwen3 4B configuration.

Reproduce the pilot on Apple Silicon or a Linux MLX CPU build:

```sh
python -m training.finetune --model mlx-community/Qwen3-0.6B-4bit \
  --data training/pilot_data --iters 1 --num-layers 2 --batch-size 1 \
  --val-batches 1 --max-seq-length 64 --adapter-path ./saati-pilot-new
```

For a quick comparison on the bundled pilot checkpoint, use one held-out English
case per capability. Run from the terminal where your Lyzr environment variables
are configured. This makes four Lyzr requests.

```sh
python -m training.compare --providers base tuned lyzr --smoke \
  --mlx-model mlx-community/Qwen3-0.6B-4bit --adapter training/pilot_adapter \
  --output ./saati-pilot-comparison.json
```

See `TEST_RESULTS.txt` for measured results and outstanding validation.
