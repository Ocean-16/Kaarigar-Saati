"""Bounded, per-subject exact PCM-reuse research; not acoustic replay detection."""
from collections import OrderedDict
import hashlib
import threading
import time
import numpy as np

from ..schemas import Assessment


class ReplayGuard:
    def __init__(self, *, ttl_seconds=300, max_entries=1000, clock=time.monotonic):
        if ttl_seconds <= 0 or max_entries <= 0:
            raise ValueError("Replay-cache limits must be positive.")
        self.ttl_seconds, self.max_entries, self.clock = ttl_seconds, max_entries, clock
        self._entries, self._lock = OrderedDict(), threading.Lock()

    def check(self, samples, rate, *, subject_id):
        if not subject_id or not isinstance(subject_id, str):
            raise ValueError("A trusted subject scope is required for replay checks.")
        samples = np.asarray(samples)
        if not np.isfinite(samples).all() or np.max(np.abs(samples)) > 1:
            raise ValueError("Invalid replay-check audio.")
        pcm = (samples.astype("float64") * 32767).round().astype("<i2")
        digest = hashlib.sha256(str(rate).encode() + b":" + pcm.tobytes()).digest()
        key, now = (subject_id, digest), self.clock()
        with self._lock:
            while self._entries and next(iter(self._entries.values())) <= now:
                self._entries.popitem(last=False)
            repeated = key in self._entries
            if not repeated:
                self._entries[key] = now + self.ttl_seconds
                while len(self._entries) > self.max_entries:
                    self._entries.popitem(last=False)
        return Assessment("exact_audio_reuse" if repeated else "no_exact_reuse_observed",
                          "subject_scoped_pcm_sha256", reason="does_not_detect_rerecorded_or_modified_replays")
