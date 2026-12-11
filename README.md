# Kaarigar Saathi

## Tech4Bharat mobile app

The native Android app lives in `frontend/` (React Native with Expo). Its FastAPI backend uses SQLite to store product photos, listings, conversations, demo help requests and submission receipts. The same new-seller and existing-seller choices are available for Amazon Karigar and Flipkart.

### Run the backend

From the repository root:

```powershell
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.api:app --host 0.0.0.0 --port 8000
```

The API reference is at http://localhost:8000/docs. For local development, use a trusted network and sample product photos. Data is stored in `backend/data/app.sqlite3`. Each app launch starts a fresh demo session. Persistent user accounts and a help-desk connection are future integrations.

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

The microphone opens only after tapping a recording or offline dictation choice. A local-model clip stops after 30 seconds. The user can discard it or explicitly send it to the configured backend. Normal close, cancel and background transitions discard the local clip. The receiving route decodes the audio in memory and passes it to the voice module; it does not save recordings in the product or conversation database. Use HTTPS for audio sent outside the USB development tunnel. Device-only dictation requires an installed offline recognizer for the chosen language. Typed words also work when model weights are unavailable.

Commands always go through the team's parser. A matched command presents the action for confirmation. Approval and rejection also show the listing and marketplace. Cancel dismisses the proposed action. Unclear or negated commands prompt a retry. Voice confirmation and final demo submission are separate.

Install the backend requirements and `voice/requirements-local.txt` into a compatible Python environment. Follow `voice/README.md` for model access and consented reference recordings. Telugu ASR uses the same small checkpoint as English and the Hindi retry. Experimental Telugu synthesis requires its own `.models/references/te.wav` and matching `te.txt`. Run `python -m voice.setup_check` before testing speech. Rebuild the Android development app after installing the frontend dependencies to include expo-audio.

The session-authenticated routes are `GET /voice/languages`, `POST /voice/interpret` (text and language), `POST /voice/transcribe?language=en` (raw WAV or mobile AAC/MP4), and `POST /voice/speak` (text and language, returns WAV). Synthesis reads text in the selected language without translating it. Ask Saathi still returns demo text; the AI agent and product intelligence remain separate integrations.

To run the backend workflow test, install `httpx` alongside the backend requirements and run `python -m unittest backend.test_workflow` from the repo root.

## Browser onboarding prototype

A standalone, mobile-first marketplace preparation app. Open index.html in a modern browser, or run `python -m http.server 8000` in this folder and open http://localhost:8000.

Use the sample phone number and demo code **123456**. Choose English or Telugu and select a marketplace. For either marketplace, choose whether you already sell there. New sellers prepare a craft description, check marketplace-specific readiness, ask Saathi for help, then review their details and open the official application. Drafts and optional photos stay in local browser storage. Use the same browser and address to resume.

Ask Saathi offers guided local replies. Voice input and read-aloud support depend on the browser, microphone permissions and installed voices. Keyboard input works throughout. SMS, seller account authorization and application submission are outside this demo.

Existing sellers can choose **Prepare a product listing** to add a product photo, write or dictate a description, and preview or hear the draft. This single editable listing is saved separately from the application in the same browser. Copy the finished text into your seller account when ready.

Craft descriptions and product listings can be reused on either marketplace. Checklist progress is saved separately for Amazon Karigar and Flipkart. The review screen opens the selected marketplace’s official site.
