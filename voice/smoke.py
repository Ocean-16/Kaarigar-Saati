"""Opt-in real local-model inference on explicitly synthetic fixtures, with saved evidence."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import time

import numpy as np
import soundfile as sf

from .audio import encode_audio
from .evaluation import transcription_metrics, latency_metrics
from .pipeline import VoiceProcessor
from .schemas import ChallengeSpec
from .speech import _models_dir, speak


def run(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    references = _models_dir() / "references"
    fixtures = []
    for language in ("en", "hi"):
        audio, rate = sf.read(references / f"{language}.wav", dtype="float32")
        fixtures.append((f"reference-{language}", encode_audio(audio, rate), language,
                         (references / f"{language}.txt").read_text().strip(), {}))
    for name, text, language, options in [
        ("challenge-en", "Zero seven two nine.", "en", {"challenge_digits": "0729"}),
        ("challenge-hi", "शून्य सात दो नौ।", "hi", {"challenge_digits": "0729"}),
        ("mixed-hi-en", "यह handmade bamboo basket है। इसकी कीमत पाँच सौ रुपये है।", "hi", {"mixed_language": True}),
        ("assamese-capture", "অনুগ্ৰহ কৰি ফটো তোলক।", "as", {}),
    ]:
        print(f"Generating synthetic fixture: {name}", flush=True)
        audio = speak(text, language)
        (output / f"{name}.wav").write_bytes(audio)
        fixtures.append((name, audio, language, text, options))
    fixtures.append(("silence", encode_audio(np.zeros(16000), 16000), "en", "", {}))
    raw, rate = sf.read(references / "en.wav", dtype="float32")
    rng = np.random.default_rng(83)
    noise = rng.normal(0, 0.025, len(raw))
    noisy = np.clip(raw + noise, -1, 1)
    background = rng.normal(0, 0.025, rate // 2)
    background_bytes = encode_audio(background, rate)
    (output / "noisy-en.wav").write_bytes(encode_audio(noisy, rate))
    fixtures.append(("noisy-en", encode_audio(noisy, rate), "en", fixtures[0][3], {"noise_reference": background_bytes}))
    processor, rows = VoiceProcessor(), []
    for index, (name, audio, language, reference, options) in enumerate(fixtures):
        options = dict(options)
        if "challenge_digits" in options:
            current = time.time()
            options["challenge"] = ChallengeSpec(name, options.pop("challenge_digits"), current, current + 180)
            options["subject_id"] = "synthetic-smoke-subject"
        result = processor.process(audio, language, assess_authenticity=True, **options)
        row = {"id": name, "source": "synthetic_fixture_not_human", "reference": reference,
               "cold_process_first_case": index == 0, "result": result.to_dict()}
        rows.append(row)
        print(json.dumps({"case": name, "status": result.status, "transcript": result.transcript,
                          "challenge": asdict(result.challenge) if result.challenge else None,
                          "total_ms": result.timings_ms["total"]}, ensure_ascii=False), flush=True)
        (output / "results.json").write_text(json.dumps({"scope": "Actual local-model inference on synthetic fixtures only; not real-speaker accuracy.", "results": rows}, ensure_ascii=False, indent=2, allow_nan=False))
        if name == "challenge-en":
            repeated = processor.process(audio, language, assess_authenticity=True, **options)
            rows.append({"id": "exact-reuse", "source": "synthetic_fixture_not_human", "reference": reference,
                         "result": repeated.to_dict()})
    from .denoise import reduce_stationary_noise
    cleaned, info = reduce_stationary_noise(noisy, rate, background)
    (output / "cleaned-en.wav").write_bytes(encode_audio(cleaned, rate))
    before = float(np.mean((noisy - raw) ** 2))
    after = float(np.mean((cleaned - raw) ** 2))
    report = {"scope": "Real model inference on synthetic fixtures, not human accuracy or FAR/FRR.",
              "results": rows, "noise_fixture": {"input_mse": before, "output_mse": after,
              "error_ratio": after / before, "info": asdict(info)},
              "latency": latency_metrics([r["result"]["timings_ms"]["total"] for r in rows]),
              "speaker_far": None, "speaker_frr": None, "pad_error_rate": None,
              "pending": "Fresh consented human recordings and held-out genuine/impostor/live/replay/synthetic evaluation."}
    (output / "results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("voice/output/model-smoke"))
    args = parser.parse_args()
    run(args.output)


if __name__ == "__main__": main()
