# Voice module handoff

This package runs on the Python machine hosting the local models. The Android
app records/uploads audio and plays replies. These models are not automatically
installed on a phone, and fully offline Android inference has not been validated.

## Backend entry point

```python
import asyncio
from voice.pipeline import VoiceProcessor
from voice.schemas import ChallengeSpec
from voice.speech import warmup_speech

warmup_speech()  # startup, before dispatching request threads
voice = VoiceProcessor()  # reuse once per backend worker

async def handle_authenticated_upload(audio_bytes, session):
    # Look these values up in validated server-side session storage.
    result = await asyncio.to_thread(
        voice.process, audio_bytes, session.language,
        subject_id=session.subject_id,
        challenge=session.current_voice_challenge,
    )
    return result.to_dict()
```

Call `warmup_speech()` in the backend startup hook before serving request threads.
The demo does this automatically (use `--no-preload` only for diagnosis).

The four existing functions remain available: `transcribe`, `speak`,
`normalize_text`, `detect_command`. See `examples/backend_usage.py`.

### Input

- A WAV/FLAC file path or encoded bytes, at most 20 MB and 60 seconds.
- Normalized audio is decoded with SoundFile. WAV PCM16 mono at 16 kHz is a
  straightforward mobile recording contract. FLAC can reduce network transfer;
  codec support in the Android app must be checked by its owner.
- AAC/M4A/Opus/WebM are not accepted by this interface. Convert at the client or
  a separately approved media gateway. The local microphone demo creates WAV.
- `language`: `en`, `hi`, `as`. Marwari remains deferred/experimental.
- Optional `noise_reference`: background-only WAV/FLAC, 0.25–10 seconds. It is
  resampled to match the recording. Detected speech in the reference is rejected.
- Optional `mixed_language=True`: English/Hindi mode. The fast path uses one
  decode and explicitly requests read-back confirmation; set `cross_check=True`
  for two independent local decodes when a slower research check is wanted.
- Optional trusted `ChallengeSpec`: ID, 4–8 ASCII digits, issue and expiry epoch
  seconds. Construct it from the backend, never from a mobile request's expected
  digits. The voice module does not generate a production challenge or count
  production attempts.

### Output (schema version 1.0)

`VoiceResult.to_dict()` is JSON-safe. It contains:

| Field | Meaning |
| --- | --- |
| `status` | `ok`, `needs_confirmation`, `retry`, or `error` |
| `transcript` / `normalized_text` | Raw recognition and conservative normalization |
| `recognition` | Provider, optional automatic language detection, alternative decodes and disagreement |
| `language` | Requested language, genuinely detected language when available, observed scripts and review status |
| `quality` / `processed_quality` | Input/cleaned duration, rate, channels, dBFS levels, possible clipping and optional detected speech duration |
| `activity` | Local VAD intervals; unavailable activity is not inferred from energy alone |
| `spectral_features` | FFT peak, spectral centroid, mean STFT flatness and frame settings |
| `noise_reduction` | Applied/skipped status, method and reason |
| `command` / `normalization` | Intent, confirmation requirement, safe corrections and ambiguous glossary hints |
| `challenge` | Exact digit match, mismatch, unclear, expired or invalid; no identity verdict |
| `authenticity` | Supplementary speaker, synthetic voice, acoustic replay, exact audio reuse and speaker-change evidence |
| `retry_prompt` | Translated text the caller can speak; `speak` does not run automatically |
| `warnings` / `errors` | Machine-readable diagnostic information and plain-language messages |
| `timings_ms` | Measured per-stage processing, queue wait and total latency |

`ok` means audio processing completed. It never means authenticated, human,
authorized, approved or safe to publish. `needs_confirmation` is distinct from
an unusable recording. The backend must bind confirmations to its pending action.
Both missing models and uncalibrated scores remain visible. `None` is used when
a measurement is unavailable. No fake confidence or probability is generated.

Assamese and Bengali share a script. Script checks do not identify a language.
Selected-language recognition is not reported as automatic language detection.

## Voice authenticity research

Install optional models separately:

```sh
python -m pip install -r voice/requirements-authenticity.txt
python -m voice.authenticity.download_models
```

Downloads are pinned and recorded with checksums in ignored `.models/` files.
Inference uses only local files. ONNX telemetry is disabled by the adapter.

| Component | Implementation and limitation |
| --- | --- |
| Speech activity | Silero VAD, pinned 16 kHz ONNX. Speech detection does not prove a human source. |
| Speaker comparison | Official WeSpeaker ResNet34-LM, 256-dimensional normalized embeddings, cosine similarity. Not calibrated for this app's languages/devices. |
| Synthetic voice research | Official AASIST ASVspoof 2019 logical-access checkpoint. Raw bona-fide logit; short inputs repeat to the official 64,600-sample window. |
| Acoustic replay research | Official ASVspoof 2021 PA LFCC-LCNN checkpoint. Inference-only BSD adaptation modernizes complex STFT output. Raw logit, not a live-person guarantee. |
| Exact reuse | Bounded per-subject PCM fingerprint cache with a five-minute default lifetime. Detects exact canonical audio reuse, not edited/re-recorded replay. |
| Multiple-speaker research | Compares speech-window embeddings. Scores remain uncalibrated by default. The optional pinned pyannote segmentation model also flags probable simultaneous overlap; neither result is diarization or an identity verdict. |

No universal acceptance thresholds are installed. Scores default to
`uncalibrated`. A `ThresholdPolicy` requires a calibration record ID, but that
metadata alone does not prove a threshold has been evaluated. The integrating
team must establish actual operating points using held-out trials.

### Enrollment and consent

`enroll_speaker` requires an active `ConsentRecord` tied to the subject and
purpose. It checks 3–5 distinct clips, 3–20 seconds each, with at least 1.5 seconds
of detected speech. It averages normalized speaker embeddings. This does not
establish that the enrollment subject is who they claim to be: the backend must
bind enrollment to secure account authentication.

Profiles contain sensitive derived voice information. They are returned only to
the backend, never inside a normal `VoiceResult`. `InMemoryProfiles` supports
subject-scoped lookup, expiry and revocation. Demo profiles expire after at most
30 minutes and are purged by the server; they disappear on shutdown. Production
encrypted persistence, access control, deletion policy and consent records
belong to the backend. No user recording is automatically used for TTS cloning.

Preserve original recordings for permitted research. Denoising/resampling for
recognition must not silently replace the evidence used by authenticity models.
Our pipeline assesses the un-denoised channel for authenticity. It rejects
substantially different stereo channels rather than hiding them in a downmix.

## Evaluation

```sh
python -m unittest discover -s voice -p 'test_*.py' -v
python -m voice.smoke --output voice/output/model-smoke
python -m voice.authenticity.smoke --output voice/output/enrollment-smoke
python -m voice.demo --smoke-file voice/output/model-smoke/results.json
```

Unit tests include explicit test doubles for consent, permissions, control flow
and error cases. The opt-in smoke runner invokes the actual local models on
synthetic voices. These are different kinds of evidence; neither constitutes
human speaker-verification accuracy.

For actual transcriptions, make a JSONL manifest with one row per recording:

```json
{"id":"clip-01","audio":"speaker-a/clip-01.wav","language":"hi","reference":"फोटो लो","speaker_id":"speaker-a","split":"test","source":"human","mixed_language":false}
```

```sh
python -m voice.evaluation recordings.jsonl --output voice/output/evaluation.json
```

The reference text is used only for scoring, never passed to the recognizer.
WER/CER use NFC, case, whitespace and punctuation normalization; numeric-word
format differences remain literal errors. Challenge accuracy should additionally
be reported using the strict digit matcher. Reports keep source/split partitions
separate and include failures as empty transcriptions, rather than dropping them.

`verification_metrics`, `calibrate_threshold` and `latency_metrics` provide
reproducible FAR/FRR, development operating points and median/p95 latency. Missing
genuine/impostor groups produce unavailable rates, not zero-error claims.

Collect consented enrollment clips and separate development/test recordings.
Keep every recording and near-duplicate out of other partitions. Include
different people, languages, microphones, distances and noise conditions. Include
live, loudspeaker replay and synthetic attacks as separate conditions. Select
thresholds only on development trials and report held-out FAR/FRR plus abstention
counts. Report model-loading latency separately from warm processing. Current
local model smoke evidence leaves FAR/FRR null because these data are missing.

## Local microphone test bench

Open the URL printed by `python -m voice.demo`. It binds only to 127.0.0.1, rejects
foreign origins and requires a per-run token for requests. Microphone access is
requested by the browser after the user presses Start. Recordings are capped at
20 seconds. Raw recordings and profiles are not automatically saved.
The page defaults to a fast verification assessment. The slower research
assessment and independent mixed-language cross-check are opt-in controls. It
also requires an explicit per-test consent checkbox before requesting
authenticity research, and a separate consent checkbox for enrollment.

You can inspect original audio, transcriptions, actual model scores, full JSON,
timings, spoken replies and the saved synthetic-model report. Exporting JSON is
an explicit user action. The three-attempt challenge counter is a research
demonstration; creating another demo challenge resets it. It is not a secure
account login or a production lockout implementation.

## Integration boundaries and remaining validation

The app/backend owns device/account authentication, nonce/session binding,
attempts/lockouts/recovery, storage encryption, microphone/camera permissions,
real human handoff, command execution, listing confirmation and marketplace APIs.
This module must not independently grant access or publish a listing.

Current unvalidated areas include genuine multi-speaker/overlap detection,
low-cost Android inference, real acoustic attacks, native Assamese quality,
mixed-language accuracy and calibrated speaker/PAD error rates. The implemented
research adapters are useful evidence-producing components, not a claim these
research problems have been solved.

Model sources: [WeSpeaker](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM)
(CC BY 4.0), [Silero](https://github.com/snakers4/silero-vad) (MIT),
[AASIST](https://github.com/clovaai/aasist) (MIT), and
[ASVspoof baseline](https://github.com/asvspoof-challenge/2021) (BSD-3-Clause for LFCC-LCNN).
Retain their notices and respect the model/dataset terms. DhVaani TTS retains
its existing noncommercial restriction.
