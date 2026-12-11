"""Reproducible error/latency metrics. No data means no claimed accuracy."""
import argparse
import json
import math
from pathlib import Path
import statistics
import unicodedata

import numpy as np


def _distance(reference, hypothesis):
    previous = list(range(len(hypothesis) + 1))
    for index, left in enumerate(reference, 1):
        current = [index]
        for offset, right in enumerate(hypothesis, 1):
            current.append(min(current[-1] + 1, previous[offset] + 1,
                               previous[offset - 1] + (left != right)))
        previous = current
    return previous[-1]


def metric_text(text):
    """NFC/case/whitespace/punctuation normalization only; no semantic correction."""
    text = unicodedata.normalize("NFC", text.casefold())
    return " ".join("".join(" " if unicodedata.category(c).startswith("P") else c for c in text).split())


def transcription_metrics(pairs):
    word_errors = character_errors = words = characters = 0
    for reference, hypothesis in pairs:
        left, right = metric_text(reference), metric_text(hypothesis)
        word_errors += _distance(left.split(), right.split())
        words += len(left.split())
        character_errors += _distance(list(left), list(right))
        characters += len(left)
    return {"word_errors": word_errors, "reference_words": words,
            "wer": word_errors / words if words else None,
            "character_errors": character_errors, "reference_characters": characters,
            "cer": character_errors / characters if characters else None}


def verification_metrics(genuine_scores, impostor_scores, threshold):
    """Higher means genuine. Inclusive >= threshold acceptance matches runtime."""
    values = [*genuine_scores, *impostor_scores, threshold]
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values):
        raise ValueError("Scores and threshold must be finite numbers.")
    false_rejects = sum(s < threshold for s in genuine_scores)
    false_accepts = sum(s >= threshold for s in impostor_scores)
    return {"genuine_trials": len(genuine_scores), "impostor_trials": len(impostor_scores),
            "false_accepts": false_accepts, "false_rejects": false_rejects,
            "far": false_accepts / len(impostor_scores) if impostor_scores else None,
            "frr": false_rejects / len(genuine_scores) if genuine_scores else None,
            "threshold": threshold}


def calibrate_threshold(genuine_scores, impostor_scores):
    """Development-set operating point; evaluate it unchanged on separate test data."""
    if not genuine_scores or not impostor_scores:
        raise ValueError("Calibration requires genuine and impostor development trials.")
    combined = sorted(set([*genuine_scores, *impostor_scores]))
    candidates = [combined[0], *[(a + b) / 2 for a, b in zip(combined, combined[1:])],
                  math.nextafter(combined[-1], math.inf)]
    results = [verification_metrics(genuine_scores, impostor_scores, t) for t in candidates]
    best = min(results, key=lambda r: (abs(r["far"] - r["frr"]), r["far"] + r["frr"], -r["threshold"]))
    return {**best, "development_equal_error_estimate": (best["far"] + best["frr"]) / 2,
            "warning": "Development operating point only; not held-out accuracy or a universal security threshold."}


def latency_metrics(milliseconds):
    if not milliseconds:
        return {"count": 0, "median_ms": None, "p95_ms": None, "max_ms": None}
    values = np.asarray(milliseconds, dtype="float64")
    if not np.isfinite(values).all() or np.any(values < 0):
        raise ValueError("Latency must be finite and non-negative.")
    return {"count": len(values), "median_ms": float(np.median(values)),
            "p95_ms": float(np.percentile(values, 95)), "max_ms": float(values.max())}


def evaluate_manifest(manifest, *, processor=None):
    """Run real ASR on JSONL recordings; references are never supplied to the recognizer."""
    from .pipeline import VoiceProcessor
    processor = processor or VoiceProcessor()
    manifest = Path(manifest).resolve()
    rows = [json.loads(line) for line in manifest.read_text().splitlines() if line.strip()]
    results, pairs, timings, seen = [], [], [], set()
    for row in rows:
        if not all(key in row for key in ("id", "audio", "language", "reference", "speaker_id", "split", "source")):
            raise ValueError("Each row needs id/audio/language/reference/speaker_id/split/source.")
        if row["id"] in seen:
            raise ValueError("Manifest IDs must be unique.")
        seen.add(row["id"])
        audio = Path(row["audio"])
        if not audio.is_absolute():
            audio = manifest.parent / audio
        result = processor.process(audio, row["language"], mixed_language=row.get("mixed_language", False),
                                   assess_authenticity=row.get("assess_authenticity", False))
        hypothesis = result.transcript or ""
        pairs.append((row["reference"], hypothesis))
        timings.append(result.timings_ms["total"])
        results.append({"id": row["id"], "speaker_id": row["speaker_id"], "split": row["split"],
                        "source": row["source"], "reference": row["reference"], "result": result.to_dict()})
    # Report each partition/source separately rather than presenting synthetic or dev data as human test accuracy.
    partitions = {}
    for row in results:
        key = row["split"] + ":" + row["source"]
        partitions.setdefault(key, []).append(row)
    grouped = {key: {**transcription_metrics([(r["reference"], r["result"]["transcript"] or "") for r in group]),
                     "latency": latency_metrics([r["result"]["timings_ms"]["total"] for r in group]),
                     "unique_speakers": len(set(r["speaker_id"] for r in group))}
               for key, group in partitions.items()}
    return {"scope": "Measured inference on this manifest only. No inferred population accuracy.",
            "partitions": grouped, "results": results,
            "speaker_verification_accuracy": None, "pad_accuracy": None,
            "pending": "Supply separate, consented genuine/impostor and live/replay/synthetic trials for FAR/FRR."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = evaluate_manifest(args.manifest)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report["partitions"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
