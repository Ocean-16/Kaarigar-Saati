# Free local voice module

The extended voice-intelligence backend interface, signal processing,
consent-based speaker research, anti-spoofing adapters, evaluation tools and
local microphone test bench are documented in [INTEGRATION.md](INTEGRATION.md).
Start there for the current handoff contract.

This module uses local multilingual Whisper small set to English for English recognition, SraVaani
for Hindi/Assamese/Marwari recognition, and DhVaani speech generation with the local
Vocos decoder. It does not use paid APIs or hosted inference.
For Hindi, an empty result or a result in an unexpected script triggers a retry
with local multilingual Whisper small explicitly set to Hindi. This catches
wrong-language identification; it does not detect every transcription error.
Downloads require internet and gated-model access. After setup, inference uses
local files only. No token belongs in source code or commits.

## Setup

From the repository root, activate `.venv`, then run:

```sh
python -m pip install -r voice/requirements-local.txt
hf auth login
python -m voice.download_models --model all
python -m voice.setup_check
```

The downloader pins the revisions used for the initial smoke tests. Models live
in the ignored `.models/` directory. `KAARIGAR_MODELS_DIR` overrides that path.

## Backend interface

```python
from voice import speak, transcribe, normalize_text, detect_command

text = transcribe("recording.wav", "hi")  # also accepts encoded audio bytes
normalized = normalize_text(text, "hi")
intent = detect_command(text, "hi")  # keeps the original transcript in the result
audio = speak("कृपया अपने उत्पाद के बारे में बताइए।", "hi")  # WAV bytes
```

Prototype languages: `en`, `hi`, `as` (Assamese, draft pending native review).
`mwr` (Marwari) remains an experimental, deferred pack. English recognition is restricted to
English. SraVaani detects the spoken language itself for Hindi/Assamese/Marwari; the
selection does not force its initial output language or translate speech. The
Hindi retry explicitly selects Hindi when the initial output script is wrong.
`speak` expects text already in the requested language. It does not translate.
Models are lazily loaded and reused. Calls are synchronous and serialized; a
FastAPI caller should run them in a worker thread rather than block its event
loop. CPU inference is supported; `VOICE_CPU_THREADS` defaults to 4.

Errors: `UnclearSpeechError` for silent/empty recognition; `VoiceSetupError` for
missing model/reference files; `ValueError` for invalid inputs. Do not turn these
errors into approvals or inventory changes. The application owns retries,
confirmation questions, pending action state and authorization.

## Reference voices

For each language, put `en.wav`/`en.txt`, `hi.wav`/`hi.txt`, or
`mwr.wav`/`mwr.txt` in `.models/references/`. The text must exactly match the
recording. Use 1–12 seconds of clean speech and only a voice you have permission
to use. The initial English/Hindi references were generated with macOS voices
for prototype testing; they are not recordings of artisans.

Marwari recognition is listed by SraVaani. Marwari generation remains
experimental: DhVaani lists low-resource Rajasthani rather than a separately
validated Marwari capability. No Hindi voice fallback is silently substituted
when a Marwari reference is missing. Native speaker testing is still required.

## Try it

```sh
python -m voice transcribe recording.wav --language hi
python -m voice speak "Please describe your product." --language en --output voice/output/english.wav
python -m voice normalize "hand made terracota" --language en
python -m voice command "मंजूर है" --language hi
python -m voice command "ফটো তোলক" --language as
python -m unittest voice.test_speech voice.test_commands voice.test_assamese
```

Current validation: local English/Hindi transcription on synthetic clips and
generated English/Hindi WAVs with recognition round trips. This is a smoke test,
not an accuracy benchmark or validation with different real speakers.
The suite includes audio input, command, signal-processing, consent, challenge,
pipeline and local HTTP tests. Spoken-command checks use macOS
Samantha and Lekha voices, not real artisan recordings. All five canonical
actions were recognized in each language, including English "Reject this
proposal". With the earlier base.en model, English "Reject it" was sometimes
transcribed as "Rejected" and deliberately requested clarification. The current
small model recognized that synthetic clip correctly, along with the other six
English regression clips. Past-tense wording is still not silently converted
into an imperative. Negated English/Hindi commands were not executed. A fluent Marwari
reviewer is not yet available. One user recording of Hindi "फोटो लो" exposed
wrong-script recognition and was used to check the Hindi retry. It is only one
speaker and phrase, not evidence of general real-speaker accuracy.
An English user recording was initially misheard as "Check a photo" by
Whisper base.en. Whisper small correctly returned "Take a photo" on that file;
it is now the English default. The same small checkpoint serves the Hindi retry,
so no additional model download is needed for this change. This observation
does not establish accuracy for other speakers or environments.
Two additional user recordings recognized "मंजूर है" and "फोटो मतलो".
The latter joined the negation and verb: the Hindi pack explicitly identifies
this observed phrase as negated, returns no command, and requests clarification.
Eight user recordings have now checked all five command types across English
and Hindi, plus negative capture/approval phrases. Approval and rejection
require confirmation; the negative phrases return no executable command.
These are development checks from one user, including recordings used to fix
the module, not a held-out accuracy evaluation or testing with varied speakers.
Results are saved locally in the ignored
`voice/output/command-validation/user-recordings-results.json` file.

The BHASHINI public microphone tester returned "फोटो ल" on a separate live
recording with three model choices. This was not a controlled comparison with
the uploaded file. The account has no API key, and a free API quota has not been
confirmed. No BHASHINI API integration is enabled.

## Assamese prototype

Select `as`, `Assamese`, or `অসমীয়া` through the Python functions (`--language as`
in the CLI). All four public functions accept this pack without API keys or new
model downloads. Command phrases and prompts below are draft translations;
passing parser tests does not establish translation or pronunciation quality.

| Action | Starting phrase |
| --- | --- |
| Capture | ফটো তোলক |
| Retake | আকৌ ফটো তোলক |
| Approve | অনুমোদন কৰক |
| Reject | নাকচ কৰক |
| Human help | মানুহৰ সৈতে কথা পাতিব বিচাৰোঁ |

Negated phrases such as `ফটো নুতুলিব` and `অনুমোদন নকৰিব` return no command
and request clarification. Bare `হয়`/`ঠিক আছে` are not standalone approvals.
The glossary includes gamocha, muga/eri/pat silk, mekhela chador, jaapi and xorai.
`পাট` is ambiguous between pat silk and jute: it prompts for clarification and
is never automatically replaced.

Recognition uses SraVaani's automatic language identification. Unexpected
scripts request a new recording. Assamese and Bengali share a script; this
check cannot distinguish those languages or guarantee the recognized language.
There is no Bengali/Hindi speech-recognition fallback for Assamese.

For initial synthesis, `tts_reference: "hi"` explicitly reuses the existing
synthetic macOS reference voice while the target text remains Assamese. This
is experimental cross-language conditioning, not a native Assamese reference
or a translation into Hindi. No user test recording is used as a reference.
To use a permitted Assamese reference, add `as.wav` and its exact transcript
`as.txt` to `.models/references/`, change `tts_reference` in `languages/as.json`
to `as`, and restart. Native speakers should review commands, negations, craft
terms, prompts and generated audio before a public demo claims Assamese quality.

Local synthetic smoke checks generated 24 kHz WAVs. The spoken reply
`অনুগ্ৰহ কৰি আপোনাৰ সামগ্ৰীৰ বিষয়ে কওক।` transcribed back with a minor script
spelling difference. The longer capture phrase `অনুগ্ৰহ কৰি ফটো তোলক।`
transcribed correctly and returned `capture`. The bare `ফটো তোলক` clip failed
recognition script validation and requested a retry. Prefer the longer phrase
for the first speaker check; short-command reliability remains unresolved.
These synthetic checks do not establish native pronunciation or real-speaker
accuracy. Audio and results are in the ignored `voice/output/assamese/` folder.

## Commands, clarification and glossary

All four required functions are implemented. `detect_command` returns a
dictionary with `command`, `status`, `candidates`, `needs_confirmation`, `reason`,
`prompt`, `original`, `normalized`, `normalization_changes`, `language` and
`language_review`.

Command IDs are `capture`, `retake`, `approve`, `reject`, `talk_to_human`.
The status is `matched`, `unclear` or `not_command`. Unrelated product
descriptions remain ordinary conversation. Questions, negated commands,
competing commands and suspicious approval/rejection wording never authorize an
action. Approve/reject intents always have `needs_confirmation=True`.
Commands recognized after glossary spelling corrections also require
confirmation. Known incomplete phrases such as Hindi "फोटो ल" return only a
candidate with a clarification prompt; they do not return an executable command.

The orchestrator must read the exact proposal/price/quantity, bind the pending
confirmation to its action ID and user, then enforce authorization before any
write. A bare yes/no is deliberately not a standalone approval command. Human
handoff is an intent; this module does not contact anyone or invent a ticket.
The backend/camera owns actual capture/retake and other actions.

`normalization_details(text, language)` in `voice.normalize` keeps the original
transcript, safe spelling changes and advisory craft-term clarification prompts.
Use ambiguity hints in the craft-description context: ordinary words such as
"lack" can be valid and are not automatically rewritten to "lacquer".
Prices, quantities, names and negation are not guessed or translated.

Use `get_prompt("unclear_speech", language)` from `voice.resources` after an
`UnclearSpeechError`, and speak the returned text when available. The
conversation layer owns the retry count, pending clarification and human
handoff. A missing translated prompt returns None, with no silent Hindi or
English fallback.

## Adding languages

Language names, aliases, provider selection, command phrases, negation words,
observed negated phrases, polite words and spoken prompts live in
`voice/languages/*.json`. Add a new
pack with a unique code/aliases, reviewed phrases/prompts and provider settings,
then add its craft terms to `glossary.json` and its permitted reference voice.
Restart the process to reload resources. No command-parser rewrite is needed.

A pack cannot add language capability to a speech model. Confirm ASR/TTS
coverage and test recordings first. A different model needs a provider adapter
in `speech.py`, while the four public function signatures remain stable.

English/Hindi resources still need real-speaker tests. Marwari native commands,
negations, craft equivalents and spoken prompts remain pending because no
fluent reviewer is currently available. Its pack only accepts the common
English command phrases for code-mixed experiments and reports its review
status explicitly. This does not count as native Marwari command support.

A full microphone UI and integration into the team's agent/backend remain
pending. This module does not claim an end-to-end commerce workflow is complete.

## Model sources and licensing

- SraVaani: https://huggingface.co/ARTPARK-IISc/SraVaani-1.0 — MIT.
- DhVaani: https://huggingface.co/ARTPARK-IISc/DhVaani-0.5 — CC BY-NC 4.0.
- Vocos: https://huggingface.co/charactr/vocos-mel-24khz.
- Whisper: https://github.com/openai/whisper — MIT; local weights, no API key.

The speech-generation weights are for noncommercial use. Reassess the model
choice before deploying this prototype for commercial commerce operations.
