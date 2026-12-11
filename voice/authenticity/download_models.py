"""Download small pinned research models. Inference itself never downloads."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import zipfile
import requests

from ..speech import _models_dir

SPEAKER_REVISION = "f0c48c298fd835726c27956a5d617bad7115627e"
VAD_REVISION = "446da2ad95fc90d67a3b12e12ea3f5410b9b3ec4"
AASIST_REVISION = "a04c9863f63d44471dde8a6abcb3b082b07cd1d1"
REPLAY_REVISION = "9b33f5eca887bd3bf629e3fb79428cd9bb7ac972"
OVERLAP_REVISION = "733a93b6473d019a773298e08cefa686894b1854"
REPLAY_URL = "https://www.asvspoof.org/asvspoof2021/pre_trained_PA_LFCC-LCNN.zip"
REPLAY_ARCHIVE_SHA256 = "fd8b43eff8d9c8e65dd7d1d71fef5d5f0e4767e4eef8d499f241d8b79551eebb"

FILES = {
    "overlap/model.onnx": f"https://huggingface.co/onnx-community/pyannote-segmentation-3.0/resolve/{OVERLAP_REVISION}/onnx/model.onnx",
    "overlap/README.md": f"https://huggingface.co/onnx-community/pyannote-segmentation-3.0/resolve/{OVERLAP_REVISION}/README.md",
    "overlap/config.json": f"https://huggingface.co/onnx-community/pyannote-segmentation-3.0/resolve/{OVERLAP_REVISION}/config.json",
    "speaker/model.onnx": f"https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM/resolve/{SPEAKER_REVISION}/voxceleb_resnet34_LM.onnx",
    "speaker/README.md": f"https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM/resolve/{SPEAKER_REVISION}/README.md",
    "vad/model.onnx": f"https://raw.githubusercontent.com/snakers4/silero-vad/{VAD_REVISION}/src/silero_vad/data/silero_vad_16k_op15.onnx",
    "vad/LICENSE": f"https://raw.githubusercontent.com/snakers4/silero-vad/{VAD_REVISION}/LICENSE",
    "synthetic/model.py": f"https://raw.githubusercontent.com/clovaai/aasist/{AASIST_REVISION}/models/AASIST.py",
    "synthetic/config.json": f"https://raw.githubusercontent.com/clovaai/aasist/{AASIST_REVISION}/config/AASIST.conf",
    "synthetic/weights.pth": f"https://raw.githubusercontent.com/clovaai/aasist/{AASIST_REVISION}/models/weights/AASIST.pth",
    "synthetic/LICENSE": f"https://raw.githubusercontent.com/clovaai/aasist/{AASIST_REVISION}/LICENSE",
    "synthetic/NOTICE": f"https://raw.githubusercontent.com/clovaai/aasist/{AASIST_REVISION}/NOTICE",
    "replay/LICENSE": f"https://raw.githubusercontent.com/asvspoof-challenge/2021/{REPLAY_REVISION}/LA/Baseline-LFCC-LCNN/LICENSE",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=("all", "speaker", "vad", "synthetic", "replay", "overlap"), default="all")
    args = parser.parse_args()
    root = _models_dir() / "authenticity"
    manifest_file = root / "manifest.json"
    manifest = json.loads(manifest_file.read_text()) if manifest_file.exists() else {}
    for name, url in FILES.items():
        if args.model != "all" and not name.startswith(args.model + "/"):
            continue
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        existing = manifest.get(name, {})
        if target.exists() and existing.get("url") == url and hashlib.sha256(target.read_bytes()).hexdigest() == existing.get("sha256"):
            print(f"Verified {name}", flush=True)
            continue
        temporary = target.with_suffix(target.suffix + ".part")
        digest = hashlib.sha256()
        try:
            with requests.get(url, stream=True, timeout=(15, 90)) as response:
                response.raise_for_status()
                with temporary.open("wb") as output:
                    for chunk in response.iter_content(1024 * 1024):
                        output.write(chunk)
                        digest.update(chunk)
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
        manifest[name] = {"url": url, "sha256": digest.hexdigest()}
        manifest_file.write_text(json.dumps(manifest, indent=2) + "\n")
        print(f"Downloaded {name}", flush=True)
    if args.model in ("all", "replay"):
        target = root / "replay" / "weights.pt"
        record = manifest.get("replay/weights.pt", {})
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == record.get("sha256"):
            print("Verified replay/weights.pt", flush=True)
        else:
            response = requests.get(REPLAY_URL, timeout=(15, 90))
            response.raise_for_status()
            if hashlib.sha256(response.content).hexdigest() != REPLAY_ARCHIVE_SHA256:
                raise ValueError("Official replay archive differs from the pinned checksum.")
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                values = archive.read("pa_trained_network.pt")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(values)
            manifest["replay/weights.pt"] = {"url": REPLAY_URL, "sha256": hashlib.sha256(values).hexdigest(),
                                               "archive_sha256": REPLAY_ARCHIVE_SHA256}
            manifest_file.write_text(json.dumps(manifest, indent=2) + "\n")
            print("Downloaded replay/weights.pt", flush=True)
    print("Local research files ready. Native-language/security evaluation is still required.")


if __name__ == "__main__":
    main()
