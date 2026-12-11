"""Bounded disk cache for fixed language-pack prompts, never user product text."""
import hashlib
import os
from pathlib import Path
import tempfile


def static_prompt_path(root, text, pack, reference, transcript, *, num_steps=16):
    if text not in pack.get("prompts", {}).values() or "{" in text:
        return None
    weights = Path(root) / "tts/model.safetensors"
    try:
        stat = weights.stat()
        material = (f"v1|{num_steps}steps|" + pack["code"] + "|" + text + "|" + transcript.read_text() +
                    "|" + str(stat.st_size) + "|" + str(stat.st_mtime_ns)).encode() + reference.read_bytes()
    except OSError:
        return None
    return Path(root) / "response-cache" / ("v1-" + hashlib.sha256(material).hexdigest() + ".wav")


def read_cached(path):
    if path is None:
        return None
    try:
        if path.stat().st_size > 2 * 1024 * 1024:
            return None
        values = path.read_bytes()
        if values[:4] == b"RIFF" and values[8:12] == b"WAVE" and len(values) > 44:
            return values
    except OSError:
        pass
    return None


def write_cached(path, values):
    if path is None or len(values) > 2 * 1024 * 1024:
        return
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".part", delete=False) as output:
            temporary = Path(output.name)
            output.write(values)
        os.replace(temporary, path)
        # Only our own fixed-prompt entries are eligible for bounded eviction.
        files = sorted(path.parent.glob("v1-*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[96:]:
            old.unlink(missing_ok=True)
    except OSError:
        pass  # A read-only deployment can still synthesize without caching.
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
