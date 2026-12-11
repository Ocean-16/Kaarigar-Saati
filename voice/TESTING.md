# Voice testing evidence

The automated suite was run after extending the original voice module. It
passed 139 tests, including local HTTP, host-origin protection, service
queueing, transport compaction, response caching, mixed-language modes and
overlap analysis tests.
Run the command again for the current count:

```sh
python -m unittest discover -s voice -p 'test_*.py' -v
```

Unit tests cover validation, known FFT/STFT signals, noise fixtures, strict
challenge matching/expiry, consent/enrollment/revocation, JSON results, model
failures, command confirmations, mixed-language review and local-demo controls.
They use clearly named test doubles where external inference is unnecessary.
These are behavior checks, not speaker or anti-spoofing accuracy measurements.

## Actual local-model runs

The opt-in smoke runners invoke the real downloaded models, not test doubles.
Their input voices are synthetic, using the existing permitted macOS references
and locally generated DhVaani clips. The reports are deliberately excluded from
Git under `voice/output/`.

| Case | Observed output |
| --- | --- |
| English product reference | “This basket is handmade. The price is 500 rupees.” |
| Hindi product reference | “यह टोकरी हाथ से बनी है इसकी कीमत पांच सौ रुपये है” |
| English digit challenge | `0729.` → exact challenge match |
| Hindi digit challenge | `शून्य सात दो नौ` → exact challenge match |
| Reused challenge audio | `exact_audio_reuse` reported |
| Assamese polite capture | `অনুগ্ৰহ কৰি ফটো তোলক` → capture |
| Silence | Retry, no transcript |
| Mixed Hindi/English | Fast mode preserved a read-back confirmation; optional independent cross-check preserves decoder disagreements |
| Added stationary noise | Transcript returned; a supplied noise reference was applied |

For the added-noise fixture, cleaned error power relative to the known synthetic
clean signal was about 0.562 times input error power. This is one synthetic noise
condition, not a claim of improved real-world transcription accuracy.

Measured sample processing times were roughly 0.4–3.8 seconds for ordinary
fixture cases on this Mac after startup. The optional two-recognizer mixed-
language cross-check is slower than the fast one-decode path. These include
different cold/warm states; they are not an Android or production latency
benchmark. Per-stage measured times are in JSON.

The real speaker encoder also completed an in-memory enrollment/verification
smoke run using three generated Hindi clips. The same synthetic reference voice
produced cosine similarity about 0.777; a different synthetic reference voice
produced about 0.005. Revocation prevented later profile retrieval. No acceptance
threshold or human identity verdict was inferred from those two scores.

The real AASIST and acoustic-replay models ran and returned finite raw scores.
They remain `uncalibrated`. In particular, an acoustic replay model is not a
synthetic-voice detector, and a bona-fide logit is not a probability.

## Human evaluation still required

Earlier development used eight recordings from the project owner. Their
temporary Voice Memos attachment paths are no longer available. They cannot be
rerun or described as new evidence for the extended pipeline.

Use `python -m voice.demo` for fresh microphone recordings. The user must grant
microphone permission and per-test consent. Inspect input playback, transcription,
quality, challenge result, raw evidence and measured latency on the page. A
speaker profile additionally requires three separately recorded enrollment clips.

FAR/FRR, acoustic replay error rates, synthetic-voice error rates, native Assamese
quality and simultaneous-speaker robustness are **not established** by the
current evidence. Use consented, separately partitioned recordings and the
evaluation functions described in `INTEGRATION.md`. Do not relabel synthetic
smoke results or test-double assertions as human accuracy.

Browser/HTTP integration also checked a real local transcription and an English
spoken reply. The reply round trip and cold/warm request timings are saved in
`voice/output/model-smoke/http-validation.json`. A cold threaded TTS-load issue
was found during browser testing; the demo now preloads speech models at startup
before dispatching request threads and can pre-cache fixed prompts. The
integration example documents the same startup step. These checks still use
synthetic input, not fresh human speech.
