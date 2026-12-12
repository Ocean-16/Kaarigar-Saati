# Kaarigar Saathi

## Website

From the repository root, start FastAPI with your existing Python environment.

```powershell
python -m uvicorn backend.api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/ for the website. FastAPI serves both the pages and the API, so the browser never needs a separate API URL. Install `backend/requirements.txt` in the Python environment if this is your first run. Keep your existing Lyzr and voice settings in the backend environment.

To start the local website with Lyzr from PowerShell, stop the server already using port 8000 and run:

```powershell
.\.venv\Scripts\python.exe -m backend.run_lyzr
```

The launcher uses `LYZR_AGENT_ID`, `LYZR_USER_ID`, and `LYZR_API_KEY` from that terminal if present. It prompts for missing values and hides the API key as you enter it. The credentials stay in the backend process environment. The launcher enables online inference so Ask Saathi can use Lyzr.

For a hosted demo, put the FastAPI service behind HTTPS so browsers can request microphone access. Set `KAARIGAR_DB` to a file on a persistent volume so submitted listings and product photos survive service restarts. Model availability and credentials depend on the voice and chat providers configured on the host.

## Tech4Bharat mobile app

The native Android app lives in `frontend/` (React Native with Expo). Its FastAPI backend uses SQLite to store product photos, listings, conversations, demo help requests and submission receipts. The same new-seller and existing-seller choices are available for Amazon Karigar and Flipkart.

### Run the backend

From the repository root:

```powershell
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.api:app --host 0.0.0.0 --port 8000
```

The API reference is at http://localhost:8000/docs. For local development, use a trusted network and sample product photos. Data is stored in `backend/data/app.sqlite3`. The mobile app keeps its demo session on the device so Submitted listings survives an app restart while the same backend database and app data are available. Persistent user accounts, draft recovery after a full close, and a help-desk connection are future integrations.

### Run the mobile app on Android

Install Node 22 LTS, JDK 17 and the Android SDK, and connect an Android phone with USB debugging enabled. From a second PowerShell terminal, run:

```powershell
cd frontend
npm install
adb reverse tcp:8000 tcp:8000
$env:EXPO_PUBLIC_API_URL = "http://127.0.0.1:8000"
$env:KAARIGAR_LOCAL_HTTP = "1"
npm run android
```

The speech module requires a native development build. For a physical device over Wi-Fi instead of USB forwarding, set the API URL to your computer’s LAN address and allow the backend port on the private network. Use HTTPS for a deployed backend.

### Try a listing

Choose a marketplace and seller path. Take a photo, confirm or retake it, enter product details (or load the marked sample), and preview the listing. Approval and demo submission are separate actions. While the camera is open, tap the microphone and say “capture”. At photo review say “retake”, or at listing review say “approve” or “reject”. Ask Saathi accepts typed or dictated questions and can save a demo human-help request.

### Voice integration on integration-nikki

Choose **Speak a command** or **Dictate**, then select the language for that utterance. Interface text is available in English and Telugu. Speech input supports the team's English, Hindi, Assamese (draft) and Marwari (experimental) packs, plus a draft Telugu pack using multilingual Whisper small. Marwari currently understands the pack’s English command phrases. Native Marwari command phrases and Telugu model quality still need speaker review.

The microphone opens only after tapping a recording or offline dictation choice. A local-model clip stops after 30 seconds. The user can discard it or explicitly send it to the configured backend. Normal close, cancel and background transitions discard the local clip. The receiving route decodes mobile AAC in the bounded voice worker, removing its temporary input file after decoding. Recordings are not stored in the product or conversation database. The app lets the artisan edit the transcript before using it. Use HTTPS for audio sent outside the USB development tunnel. Device-only dictation requires an installed offline recognizer for the chosen language. Typed words also work when model weights are unavailable.

Commands always go through the team's parser. A matched command presents the action for confirmation. Approval and rejection also show the listing and marketplace. Cancel dismisses the proposed action. Unclear or negated commands prompt a retry. Voice confirmation and final demo submission are separate.

Install the backend requirements and `voice/requirements-local.txt` into a compatible Python environment. Follow `voice/README.md` for model access and consented reference recordings. Telugu ASR uses the same small checkpoint as English and the Hindi retry. Experimental Telugu synthesis requires its own `.models/references/te.wav` and matching `te.txt`. Run `python -m voice.setup_check` before testing speech. Rebuild the Android development app after installing the frontend dependencies to include expo-audio.

The session-authenticated routes are `GET /voice/languages`, `POST /voice/interpret` (text and language), `POST /voice/transcribe?language=en` (raw WAV or mobile AAC/MP4), and `POST /voice/speak` (text and language, returns WAV). Synthesis reads text in the selected language without translating it. The updated voice pipeline leaves identity checks and marketplace approval separate from ordinary dictation.

For a local English smoke test, install the backend requirements, `openai-whisper==20250625`, and a compatible Transformers release, then run `python -m voice.download_models --model english` and `python -m voice.download_mms --language en`. The public MMS model is for noncommercial use. Set `KAARIGAR_TTS_PROVIDER=mms` in the backend terminal to use installed MMS voices for English, Hindi or Assamese. Telugu keeps its existing Whisper and DhVaani configuration. Install the additional local dependencies and gated model files described in [voice/README.md](voice/README.md) for the full language setup. If the full voice runtime is installed, set `KAARIGAR_VOICE_PRELOAD=1` to warm it up before serving requests.

Ask Saathi now uses the updated Person 4 agent and hybrid RAG, with history scoped to the authenticated demo session. The current mobile screens use separate listing buttons. The conversation API also supports the agent’s consent-based demo listing workflow.

To run the backend workflow test, install `httpx` alongside the backend requirements and run `python -m unittest backend.test_workflow` from the repo root.

## Team integration

The integration branch combines main at `10754d3`, Person 3 at `1d04ccb`, and the Python source/tests from Person 4's archive at `8e10e11`. The backend also incorporates Ocean at `29f47e4`, including the session-backed agent adapter and `POST /conversation/photo`. The Android UI does not yet act on camera directives from chat. The archive's training scripts and synthetic datasets are included; model adapter binaries and runtime caches are excluded. Windows session locking and the broken intelligence requirements line are fixed locally.

On the product details screen, choose **Check my product photo**. Person 3's pipeline checks image quality before invoking vision. Suggestions and questions remain provisional. Choose **Use suggested name and description** to copy them into editable fields, then review and approve normally. Analysis never creates or approves a listing. Poor photos produce retake guidance; unavailable vision leaves manual entry available.

Install `backend/requirements.txt`. For local inference, run Ollama with `qwen3:4b-instruct`, `qwen3-vl:2b-instruct` and `bge-m3`. Configure `SAATI_MODEL` and `OLLAMA_URL` if needed. Person 4's agent supports its Lyzr provider through environment configuration; no credentials are included. Set `SAATI_OFFLINE=1` to restrict model transport to loopback. The backend includes reviewed Amazon Karigar FAQ excerpts and uses text retrieval when the optional Chroma vector index is unavailable. Tavily discovery needs `TAVILY_API_KEY`. The assistant reports insufficient evidence if it cannot verify an answer. Live models, Telugu quality and native phone behavior need device testing.

Person 3's marketplace simulator and pricing modules are included and tested separately. Mobile submission still uses the existing receipt demo: the simulator requires confirmed material, category, price and quantity that this screen does not collect yet. No real marketplace publication occurs.

Run the mobile/agent regression checks from this checkout:

```powershell
python -m unittest backend.test_team_integration backend.test_workflow backend.test_agent_integration backend.test_voice_integration voice.test_commands voice.test_assamese voice.test_speech tests.test_person4_integration
python -m unittest discover -s intelligence/tests -p "test_*.py"
python -m unittest discover -s marketplace/tests -p "test_*.py"
```

Run `python -m unittest tests.test_rag_upgrade tests.test_tool_workflow` for the agent and retrieval checks. Future teammate changes should be fetched and merged into this branch, followed by these checks. The original parent checkout remains on `nikki`.

## Browser onboarding prototype

A standalone, mobile-first marketplace preparation app. Open index.html in a modern browser, or run `python -m http.server 8000` in this folder and open http://localhost:8000.

Use the sample phone number and demo code **123456**. Choose English or Telugu and select a marketplace. For either marketplace, choose whether you already sell there. New sellers prepare a craft description, check marketplace-specific readiness, ask Saathi for help, then review their details and open the official application. Drafts and optional photos stay in local browser storage. Use the same browser and address to resume.

Ask Saathi offers guided local replies. Voice input and read-aloud support depend on the browser, microphone permissions and installed voices. Keyboard input works throughout. SMS, seller account authorization and application submission are outside this demo.

Existing sellers can choose **Prepare a product listing** to add a product photo, write or dictate a description, and preview or hear the draft. This single editable listing is saved separately from the application in the same browser. Copy the finished text into your seller account when ready.

Craft descriptions and product listings can be reused on either marketplace. Checklist progress is saved separately for Amazon Karigar and Flipkart. The review screen opens the selected marketplace’s official site.
