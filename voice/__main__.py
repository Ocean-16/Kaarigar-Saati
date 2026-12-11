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
    process = sub.add_parser("process", help="Combined backend processing result")
    process.add_argument("audio", type=Path)
    process.add_argument("--language", required=True, choices=language_codes())
    process.add_argument("--mixed", action="store_true")
    process.add_argument("--cross-check", action="store_true", help="Slower independent mixed-language decode")
    process.add_argument("--noise-reference", type=Path)
    process.add_argument("--challenge-file", type=Path, help="Trusted backend challenge JSON; not client-supplied context")
    process.add_argument("--skip-authenticity", action="store_true", help="Legacy option; research is already opt-in")
    process.add_argument("--authenticity", choices=("verification", "research"), help="Use only with recorded speaker consent")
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
        elif args.action == "process":
            from .pipeline import process_audio
            from .schemas import ChallengeSpec
            challenge = ChallengeSpec(**json.loads(args.challenge_file.read_text())) if args.challenge_file else None
            result = process_audio(args.audio, args.language, mixed_language=args.mixed,
                                   cross_check=args.cross_check,
                                   noise_reference=args.noise_reference, challenge=challenge,
                                   assess_authenticity=bool(args.authenticity) and not args.skip_authenticity,
                                   assessment_level=args.authenticity or "verification")
            print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2, allow_nan=False))
        else:
            print(json.dumps(detect_command(args.text, args.language), ensure_ascii=False, indent=2))
    except (ValueError, VoiceError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
