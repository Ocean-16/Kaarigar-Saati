"""Check local prerequisites without displaying credentials or calling paid APIs."""

from importlib import metadata
from pathlib import Path
import platform
from .resources import get_language_pack, language_codes


def main():
    root = Path(__file__).resolve().parents[1]
    print(f"Project: {root}")
    print(f"Python: {platform.python_version()} ({platform.machine()})")
    missing = []
    for name in (
        "torch", "torchaudio", "transformers", "huggingface-hub",
        "soundfile", "scipy", "sentencepiece", "python-dotenv",
        "einops", "vocos", "pydub", "tensorboard",
        "openai-whisper",
    ):
        try:
            print(f"{name}: {metadata.version(name)}")
        except metadata.PackageNotFoundError:
            missing.append(name)
            print(f"{name}: MISSING")

    if not missing:
        import torch
        import torchaudio
        import soundfile
        from transformers import AutoModel
        from dotenv import load_dotenv
        from huggingface_hub import get_token

        load_dotenv(root / ".env", override=False)
        print("Runtime imports: OK")
        print(f"Apple GPU available: {torch.backends.mps.is_available()}")
        print("Hugging Face login: " + ("configured" if get_token() else "needed"))
        print("No token values are displayed.")
    for name, artifact in (("asr", "model-asr.fp16.ts"), ("tts", "model.safetensors"), ("vocoder", "pytorch_model.bin")):
        location = root / ".models" / name
        print(f"{name.upper()} model: " + (
            "files present" if (location / artifact).is_file()
            else "not downloaded yet"
        ))
    for language in language_codes():
        folder = root / ".models" / "references"
        reference = get_language_pack(language).get("speech", {}).get("tts_reference", language)
        ready = (folder / f"{reference}.wav").is_file() and (folder / f"{reference}.txt").is_file()
        label = f"{language} reference ({reference})" if reference != language else f"{language} reference"
        print(label + ": " + ("configured" if ready else "needed"))
    print("English recognition model: " + ("files present" if (root / ".models" / "whisper" / "small.pt").is_file() else "needed"))
    print("Hindi recognition model: " + ("files present" if (root / ".models" / "whisper" / "small.pt").is_file() else "needed"))
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
