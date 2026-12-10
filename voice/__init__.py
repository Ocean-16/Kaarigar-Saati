"""Free, local speech services for the Kaarigar Saathi prototype."""

from .speech import speak, transcribe
from .normalize import normalize_text
from .commands import detect_command

__all__ = ["speak", "transcribe", "normalize_text", "detect_command"]
