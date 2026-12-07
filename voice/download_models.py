"""Download and verify local model files without creating a hosted endpoint."""

import argparse
import json
from pathlib import Path
import sys


REPOSITORIES = {
    "asr": ("ARTPARK-IISc/SraVaani-1.0", "a7254684e699e464fb70d10ad301e28fa0330cad"),
    "tts": ("ARTPARK-IISc/DhVaani-0.5", "582a342b3eb310f973a8e0af06798b453234b6ab"),
    "vocoder": ("charactr/vocos-mel-24khz", "0feb3fdd929bcd6649e0e7c5a688cf7dd012ef21"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=("asr", "tts", "vocoder", "english", "hindi", "all"), default="asr")
    args = parser.parse_args()
    from dotenv import load_dotenv
    from huggingface_hub import HfApi, get_token, snapshot_download
    from huggingface_hub.errors import GatedRepoError, HfHubHTTPError

    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env", override=False)
    if args.model in ("english", "hindi"):
        return download_whisper(root, "small")
    token = get_token()
    if not token:
        print("Sign in first with: .venv/bin/hf auth login", file=sys.stderr)
        print("Use a download/read token. Do not paste it into chat.", file=sys.stderr)
        return 1
    selected = REPOSITORIES if args.model == "all" else {args.model: REPOSITORIES[args.model]}
    api = HfApi(token=token)
    for name, (repository, revision) in selected.items():
        try:
            api.model_info(repository, revision=revision)
            target = root / ".models" / name
            print(f"Downloading {repository} at revision {revision}", flush=True)
            snapshot_download(
                repo_id=repository,
                revision=revision,
                token=token,
                local_dir=target,
                cache_dir=root / ".models" / "hub-cache",
                max_workers=2,
            )
            (target / "download.json").write_text(json.dumps({
                "repository": repository,
                "revision": revision,
                "note": "Files downloaded; inference still requires a smoke test.",
            }, indent=2) + "\n", encoding="utf-8")
            print(f"Saved to {target}", flush=True)
        except GatedRepoError:
            print(f"Access needed: https://huggingface.co/{repository}", file=sys.stderr)
            return 1
        except HfHubHTTPError as error:
            status = getattr(getattr(error, "response", None), "status_code", "unknown")
            print(f"Download failed (HTTP {status}). Check login, access and connection.", file=sys.stderr)
            return 1
        except OSError:
            print("Download failed. Check available disk space and network access.", file=sys.stderr)
            return 1
    if args.model == "all":
        return download_whisper(root, "small")
    return 0


def download_whisper(root, name):
    import whisper
    print(f"Downloading/verifying the free local model {name}", flush=True)
    try:
        whisper.load_model(name, device="cpu", download_root=str(root / ".models" / "whisper"))
    except (OSError, RuntimeError):
        print("Model download failed. Check network access and disk space.", file=sys.stderr)
        return 1
    print(f"Model {name} ready locally.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
