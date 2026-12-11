"""Filesystem-private, transactional local conversation state."""
from contextlib import contextmanager, closing
from dataclasses import asdict
import os
if os.name == "nt":
    import msvcrt
else:
    import fcntl
import json
from pathlib import Path
import re
import sqlite3

from shared.schemas import AgentState, ProductData


@contextmanager
def session_file_lock(lockfile):
    with os.fdopen(os.open(lockfile, os.O_CREAT | os.O_RDWR, 0o600), "r+b") as lock:
        if os.name == "nt":
            if lock.seek(0, 2) == 0:
                lock.write(b"\0")
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


class SessionStore:
    def __init__(self, directory=None):
        self.directory = Path(directory or os.getenv("SAATI_STATE_DIR", ".saati"))
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.directory / "sessions.db"
        descriptor = os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600)
        os.close(descriptor)
        self.path.chmod(0o600)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, state TEXT NOT NULL)")

    @contextmanager
    def edit(self, session_id):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", session_id):
            raise ValueError("Invalid session identifier")
        # Serialize one session's turns without holding a database-wide write lock.
        lockfile = self.directory / f"{session_id}.lock"
        with session_file_lock(lockfile):
            with closing(sqlite3.connect(self.path, timeout=10)) as db:
                row = db.execute("SELECT state FROM sessions WHERE id = ?", (session_id,)).fetchone()
                state = AgentState(session_id=session_id)
                if row:
                    saved = json.loads(row[0])
                    saved["product"] = ProductData(**saved["product"])
                    state = AgentState(**saved)
                yield state
                with db:
                    db.execute(
                        "INSERT INTO sessions VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET state=excluded.state",
                        (session_id, json.dumps(asdict(state), ensure_ascii=False, allow_nan=False)),
                    )
