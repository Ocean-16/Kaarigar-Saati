import argparse
from io import BytesIO
import os
from pathlib import Path
import textwrap
import wave

from agent.chatbot import Chatbot
from agent.llm import LLMError
from voice.resources import language_codes
from voice.speech import VoiceError, speak, transcribe


def speak_reply(text, language):
    segments = textwrap.wrap(text, width=480, break_long_words=False, break_on_hyphens=False)
    if len(segments) == 1:
        return speak(segments[0], language)
    output = BytesIO()
    with wave.open(output, "wb") as combined:
        for index, segment in enumerate(segments):
            with wave.open(BytesIO(speak(segment, language)), "rb") as chunk:
                if index == 0:
                    combined.setnchannels(chunk.getnchannels())
                    combined.setsampwidth(chunk.getsampwidth())
                    combined.setframerate(chunk.getframerate())
                if (combined.getnchannels(), combined.getsampwidth(), combined.getframerate()) != (
                    chunk.getnchannels(), chunk.getsampwidth(), chunk.getframerate()
                ):
                    raise VoiceError("Speech output formats do not match.")
                combined.writeframes(chunk.readframes(chunk.getnframes()))
    return output.getvalue()


def main():
    parser = argparse.ArgumentParser(description="Karigari Saati local terminal assistant")
    parser.add_argument("--session", default="local", help="Session ID to save and restore")
    parser.add_argument("--offline", action="store_true", help="Disable live web search")
    parser.add_argument("--voice-language", choices=language_codes())
    parser.add_argument("--audio-output", type=Path, help="Overwrite this WAV with each spoken reply")
    args = parser.parse_args()
    if args.audio_output and not args.voice_language:
        parser.error("--audio-output requires --voice-language")
    if args.offline:
        os.environ["SAATI_OFFLINE"] = "1"
    chatbot = Chatbot(session_id=args.session)
    print("Welcome to Karigari Saati!")
    print("Type 'exit' to stop.\n")
    while True:
        try:
            message = input("Karigari: ")
        except (EOFError, KeyboardInterrupt):
            break
        if message.strip().lower() == "exit":
            break
        try:
            if args.voice_language and message.startswith("/audio "):
                message = transcribe(Path(message.removeprefix("/audio ").strip()).expanduser(),
                                     args.voice_language)
            reply = chatbot.chat(message)
            print("Saati:", reply, end="\n\n")
            if args.audio_output:
                wav = speak_reply(chatbot.voice_text or reply, args.voice_language)
                args.audio_output.write_bytes(wav)
        except (LLMError, VoiceError, ValueError, OSError) as error:
            print("Saati:", str(error), end="\n\n")


if __name__ == "__main__":
    main()
