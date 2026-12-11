"""Local powerset speech segmentation; local slots are not global identities.

ONNX Community pyannote segmentation 3.0, MIT. The seven argmax classes
represent silence, three individual local speakers and three speaker pairs.
Model labels are research evidence, never proof of speaker count or identity.
"""
from dataclasses import dataclass
import numpy as np

from ..audio import resample_audio
from .models import ModelUnavailable, onnx_session


@dataclass(frozen=True)
class OverlapResult:
    status: str
    method: str
    overlap_duration_seconds: float
    analyzed_duration_seconds: float
    segments: tuple[tuple[float, float], ...]
    reason: str = "pretrained_argmax; uncalibrated_on_project_speakers"
    max_local_speakers: int = 0


def _overlap_regions(logits, duration, *, minimum_seconds=0.2):
    values = np.asarray(logits)
    if values.ndim != 2 or values.shape[1] != 7 or not len(values) or not np.isfinite(values).all():
        raise ModelUnavailable("Invalid overlap-model output.")
    # Do not interpret raw logits as calibrated probabilities.
    active = np.argmax(values, axis=-1) >= 4
    step = duration / len(active)
    edges = np.diff(np.r_[False, active, False].astype(int))
    return [(float(s * step), float(min(duration, e * step)))
            for s, e in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1))
            if (e - s) * step >= minimum_seconds]


class OverlapDetector:
    model_id = "pyannote-segmentation-3.0-onnx-733a93b6"

    def analyze(self, samples, sample_rate_hz):
        audio = resample_audio(samples, sample_rate_hz)
        if not 1600 <= len(audio) <= 16000 * 60 or not np.isfinite(audio).all():
            raise ValueError("Overlap analysis needs 0.1–60 seconds of finite mono audio.")
        session = onnx_session("overlap")
        regions = []
        max_local_speakers = 0
        # Original training uses ten-second windows. Pad short tails, trim the
        # padded output and merge overlapping windows. Slots reset per window.
        window, hop = 160000, 80000
        starts = list(range(0, max(1, len(audio) - window + 1), hop))
        if starts[-1] + window < len(audio):
            starts.append(max(0, len(audio) - window))
        for start in sorted(set(starts)):
            part = audio[start:start + window]
            length = len(part)
            padded = np.pad(part, (0, window - length))
            output = session.run(None, {"input_values": padded[None, None].astype("float32")})[0]
            if output.ndim != 3 or output.shape[0] != 1 or output.shape[2] != 7:
                raise ModelUnavailable("Unexpected overlap-model dimensions.")
            frame_count = max(1, round(output.shape[1] * length / window))
            valid = output[0, :frame_count]
            # Validate before argmax. Ignore fleeting slot switches under 0.5 s.
            local_regions = _overlap_regions(valid, length / 16000)
            labels = np.argmax(valid, axis=-1)
            classes = ((1, 4, 5), (2, 4, 6), (3, 5, 6))
            step = length / 16000 / frame_count
            count = sum(np.count_nonzero(np.isin(labels, members)) * step >= 0.5 for members in classes)
            max_local_speakers = max(max_local_speakers, count)
            for left, right in local_regions:
                regions.append((left + start / 16000, right + start / 16000))
        merged = []
        for left, right in sorted(regions):
            if merged and left <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(right, merged[-1][1]))
            else:
                merged.append((left, right))
        status = "possible_overlap" if merged else "possible_multiple_speakers" if max_local_speakers > 1 else "no_overlap_flagged"
        return OverlapResult(status,
                             self.model_id, sum(b - a for a, b in merged),
                             len(audio) / 16000, tuple(merged), max_local_speakers=int(max_local_speakers))
