# Saati — Combined tool workflow source

This bundle already includes the patch. Ignore the incremental installation section below. See START_HERE.txt.

This incremental update is based on the uploaded `Saati_Person4_Agent_Update.zip`, not a verified GitHub checkout. It adds an explicit client camera directive, request correlation, retake safeguards and submission status validation to the existing agent and demo backend. No real seller account or Amazon API is used. Existing provider, RAG and training files are unchanged.

## Installation

Extract this update into Downloads, leaving your working project in `~/Downloads/Saati_Person4_Agent_Update`.

```sh
python3 "$HOME/Downloads/Saati_Tool_Workflow_Update/apply_update.py" --project "$HOME/Downloads/Saati_Person4_Agent_Update"
```

After a successful dry run, repeat with `--apply`. The installer checks source hashes, aborts on conflicts, backs up changed files outside the project, and does not touch `.env`, models, databases or virtual environments. Do not delete your existing project. Run from a stopped demo server; restart after installation.

## Tests

Use your existing Python environment with the backend dependencies installed. From the working project:

```sh
SAATI_OFFLINE=1 HF_HUB_OFFLINE=1 python3 -m unittest discover -s tests -p 'test_tool_workflow.py' -v
```

All tests (optional):

```sh
SAATI_OFFLINE=1 HF_HUB_OFFLINE=1 python3 -m unittest discover -s tests -p 'test*.py' -v
SAATI_OFFLINE=1 HF_HUB_OFFLINE=1 python3 -m unittest backend.test_agent_integration backend.test_workflow -v
```

These tests use scripted model decisions and temporary databases, not live Lyzr or Ollama inference. The fixture price (450 INR) is not market data and never overwrites the seller's 350 INR chosen price.

## Person 2 integration contract (demo)

The existing `/conversation` API can return `agent_result.action = "upload_image"` with `agent_result.data.camera`:

```json
{"action":"open_camera","mode":"capture","request_id":"<opaque server request id>","user_gesture_required":true}
```

`mode` is `capture` or `retake`. The app should display a camera action and open CameraX only after an explicit user gesture and native permission checks. It must not automatically activate hardware on an AI response. Send JPEG bytes to `/images` using the same demo session authorization. Send its returned `image_id` and the outstanding `request_id` to `/conversation/photo`:

```json
{"image_id":"<returned id>","request_id":"<camera request id>"}
```

A low-resolution image returns a retake directive; show the new directive to the user. Successful attachment returns an image preview requiring approval. When present, a request ID must match the active request. Old clients can still attach without a request ID; this compatibility mode is not a strong production replay safeguard. Retakes reject reuse of the previous image ID, not visually duplicate images. Completed, paused and human-handoff workflows reject photo attachments. Image quality is only a resolution check in this demo, not actual blur, composition or product recognition.

The existing mock flow requires explicit product detail confirmation, photo approval, draft generation consent, listing approval, marketplace selection if missing and final submission consent. All demo submissions are simulated. A returned receipt is not an active Amazon listing. `publication_verified` remains false and common listing URL fields are removed from submission receipts. Real publication must use a separate status verification operation and an authorized eligible business representative. Never point this demo's submission endpoints at a real seller API without production authentication, review-bound approval IDs, authorization and idempotency/replay handling. Demo session tokens and unbound text confirmations are not production-grade user authentication or approval.

## Person 3 integration

The existing `AgentTools` callbacks remain the boundary: `check_image_quality(image_id)`, `analyse_image(image_id)`, `recommend_price(product)`, `prepare_payload(listing, marketplace)`, `submit_listing(payload, approval_id)`. Supply verified pricing data with a valid finite positive number; mark fixtures `simulated: true`. The seller chooses and confirms their own price. No actual market search or Amazon SP-API is implemented by this update. Live tools require approved backend authorization and agreed input/output contracts. The demo uses a simulated submission and no actual publication.

## Remaining

- Run these tests on the working Mac; test live Lyzr separately, including structured outputs and fallback.
- Connect Android's camera/upload interface and replace demo image checks with Person 3's real tools.
- Connect real market analysis, approved listing payloads and status verification.
- Replace demo authentication and simple text approvals with production-grade session security and review-bound approvals; add explicit support for additional languages and test with native speakers.
- Integrate genuine human assistance delivery. Current handoff state indicates assistance is needed, not that a human was contacted.

No model fine-tuning is required for this update. No API key is included.
