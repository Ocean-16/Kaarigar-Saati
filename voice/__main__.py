"""Run with python -m voice --help."""
import argparse
import json
from pathlib import Path

from .speech import VoiceError, speak, transcribe
from .normalize import normalize_text
from .commands import detect_command
from .resources import language_codes


def main():
    parser = argparse.ArgumentParser(description="Free local speech tools")
    sub = parser.add_subparsers(dest="action", required=True)
    listen = sub.add_parser("transcribe")
    listen.add_argument("audio", type=Path)
    listen.add_argument("--language", required=True, choices=language_codes())
    talk = sub.add_parser("speak")
    talk.add_argument("text")
    talk.add_argument("--language", required=True, choices=language_codes())
    talk.add_argument("--output", type=Path, required=True)
    for name in ("normalize", "command"):
        item = sub.add_parser(name)
        item.add_argument("text")
        item.add_argument("--language", required=True, choices=language_codes())
    args = parser.parse_args()
    try:
        if args.action == "transcribe":
            print(transcribe(args.audio, args.language))
        elif args.action == "speak":
            audio = speak(args.text, args.language)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_bytes(audio)
            print(f"Saved WAV: {args.output.resolve()}")
        elif args.action == "normalize":
            print(normalize_text(args.text, args.language))
        else:
            print(json.dumps(detect_command(args.text, args.language), ensure_ascii=False, indent=2))
    except (ValueError, VoiceError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
