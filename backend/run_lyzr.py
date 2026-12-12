"""Start the local website with credentials in the backend process environment."""
import os
import sys
from getpass import getpass

import uvicorn


def main():
    fields = {
        "LYZR_AGENT_ID": "Lyzr agent ID",
        "LYZR_USER_ID": "Lyzr user ID",
        "LYZR_API_KEY": "Lyzr API key (hidden)",
    }
    for name, label in fields.items():
        value = os.environ.get(name, "").strip()
        if not value:
            if not sys.stdin.isatty():
                raise SystemExit(f"Set {name} or run this command in an interactive terminal.")
            read = getpass if name == "LYZR_API_KEY" else input
            value = read(f"{label}: ").strip()
        if not value:
            raise SystemExit(f"{name} is required to start with Lyzr.")
        os.environ[name] = value

    os.environ["SAATI_OFFLINE"] = "0"
    os.environ.setdefault("KAARIGAR_TTS_PROVIDER", "mms")
    uvicorn.run("backend.api:app", host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
