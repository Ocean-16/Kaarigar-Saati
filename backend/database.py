"""SQLite persistence for the mobile demo. Product rows are immutable review snapshots."""
import os
import sqlite3
from contextlib import contextmanager, closing
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException


def new_id():
    return uuid4().hex


@contextmanager
def db():
    path = Path(os.environ.get("KAARIGAR_DB", Path(__file__).with_name("data") / "app.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        yield conn


def initialize():
    with db() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS images(id TEXT PRIMARY KEY, session TEXT REFERENCES sessions, jpeg BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS products(id TEXT PRIMARY KEY, session TEXT REFERENCES sessions,
                market TEXT NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL, image TEXT REFERENCES images,
                status TEXT NOT NULL DEFAULT 'draft', approval TEXT UNIQUE, receipt TEXT UNIQUE);
            CREATE TABLE IF NOT EXISTS messages(session TEXT REFERENCES sessions, role TEXT, message TEXT);
            CREATE TABLE IF NOT EXISTS assistance(id TEXT PRIMARY KEY, session TEXT REFERENCES sessions, message TEXT);
        """)


def save_product(data):
    with db() as c:
        if not c.execute("SELECT 1 FROM images WHERE id=? AND session=?", (data["image_id"], data["session"])).fetchone():
            raise HTTPException(404, "Photo unavailable")
        product_id = new_id()
        c.execute("INSERT INTO products(id,session,market,title,description,image) VALUES(?,?,?,?,?,?)",
                  (product_id, data["session"], data["market"], data["title"], data["description"], data["image_id"]))
        return product_id


def save_conversation(session_id, message):
    with db() as c:
        c.executemany("INSERT INTO messages VALUES(?,?,?)",
                      [(session_id, role, text) for role, text in message.items()])


def submit_listing(payload, approval_id):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT * FROM products WHERE id=? AND session=?",
                        (payload["product_id"], payload["session"])).fetchone()
        if not row or row["approval"] != approval_id or row["status"] not in ("approved", "submitted"):
            raise HTTPException(409, "Approve this listing before submission")
        receipt = row["receipt"] or new_id()
        c.execute("UPDATE products SET status='submitted',receipt=? WHERE id=?", (receipt, row["id"]))
        return {"receipt": receipt, "market": row["market"], "simulated": True}
