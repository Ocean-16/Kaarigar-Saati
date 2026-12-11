"""Free, local speech services for the Kaarigar Saathi prototype."""

from .speech import speak, transcribe
from .normalize import normalize_text
from .commands import detect_command

def process_audio(audio, language, **options):
    """Lazy import keeps the original text-only command tools lightweight."""
    from .pipeline import process_audio as process
    return process(audio, language, **options)


__all__ = ["speak", "transcribe", "normalize_text", "detect_command", "process_audio"]
