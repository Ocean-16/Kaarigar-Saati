"""Actual enrollment/verification on synthetic voices only, with no identity claim."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import time

import soundfile as sf

from ..speech import _models_dir, speak
from .speaker import ConsentRecord, InMemoryProfiles, enroll_speaker, verify_speaker


def run(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    texts = ["यह टोकरी मैंने अपने हाथों से बांस की पतली पट्टियों से बनाई है।",
             "मेरे परिवार में यह काम कई पीढ़ियों से किया जाता रहा है।",
             "इस उत्पाद को बनाने में समय और बहुत सावधानी की जरूरत होती है।"]
    clips = []
    for index, text in enumerate(texts, 1):
        print(f"Generating synthetic enrollment fixture {index}", flush=True)
        data = speak(text, "hi")
        (output / f"clip-{index}.wav").write_bytes(data)
        clips.append(data)
    now = time.time()
    consent = ConsentRecord("synthetic-fixture-not-a-person", "synthetic-local-test", now,
                            now + 1800, "synthetic-fixture-v1")
    profile = enroll_speaker(clips, subject_id=consent.subject_id, consent=consent)
    references = _models_dir() / "references"
    probe, rate = sf.read(references / "hi.wav", dtype="float32")
    same = verify_speaker(probe, rate, profile, subject_id=consent.subject_id)
    other, rate = sf.read(references / "en.wav", dtype="float32")
    different = verify_speaker(other, rate, profile, subject_id=consent.subject_id)
    store = InMemoryProfiles()
    store.add(profile)
    store.revoke(subject_id=consent.subject_id)
    try:
        store.get(profile.profile_id, subject_id=consent.subject_id)
        revoked = False
    except ValueError:
        revoked = True
    report = {"scope": "Actual local model flow on synthetic voices; not human identity accuracy.",
              "enrollment_clips": 3, "same_synthetic_reference_voice": asdict(same),
              "different_synthetic_reference_voice": asdict(different), "revocation_verified": revoked,
              "speaker_far": None, "speaker_frr": None}
    (output / "results.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report, indent=2), flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("voice/output/enrollment-smoke"))
    args = parser.parse_args()
    run(args.output)


if __name__ == "__main__": main()
