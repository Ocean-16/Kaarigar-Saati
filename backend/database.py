"""SQLite persistence for the mobile demo. Product rows are immutable review snapshots."""
import json
import os
import math
import sqlite3
from contextlib import contextmanager, closing
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException


def new_id():
    return uuid4().hex


def db_path():
    return Path(os.environ.get("KAARIGAR_DB", Path(__file__).with_name("data") / "app.sqlite3")).resolve()


@contextmanager
def db():
    path = db_path()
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
            CREATE TABLE IF NOT EXISTS agent_states(session TEXT PRIMARY KEY REFERENCES sessions, state TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS agent_submission_snapshots(
                product TEXT PRIMARY KEY REFERENCES products, payload TEXT NOT NULL);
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


def _submit_listing(connection, product_id, owner, approval_id):
    row = connection.execute("SELECT * FROM products WHERE id=? AND session=?",
                             (product_id, owner)).fetchone()
    if (not row or not isinstance(approval_id, str) or not approval_id
            or row["approval"] != approval_id or row["status"] not in ("approved", "submitted")):
        raise HTTPException(409, "Approve this listing before submission")
    receipt = row["receipt"] or new_id()
    connection.execute("UPDATE products SET status='submitted',receipt=? WHERE id=?", (receipt, row["id"]))
    return {"receipt": receipt, "market": row["market"], "simulated": True}


def submit_listing(payload, approval_id):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        return _submit_listing(c, payload["product_id"], payload["session"], approval_id)


def submit_confirmed_agent_listing(owner, payload, approval_id):
    """Record and submit the agent's consent-bound snapshot atomically."""
    market, title, description = payload["market"], payload["title"], payload["description"]
    price, quantity, image_id = payload["price"], payload["quantity"], payload["image_id"]
    if (market not in {"Amazon Karigar", "Flipkart"}
            or not isinstance(title, str) or not 0 < len(title.strip()) <= 150
            or not isinstance(description, str) or not 0 < len(description.strip()) <= 1500
            or not isinstance(image_id, str) or not image_id
            or type(price) not in (int, float) or not math.isfinite(price) or price <= 0
            or type(quantity) is not int or quantity < 0
            or not isinstance(approval_id, str) or not approval_id):
        raise HTTPException(422, "Listing snapshot is invalid")

    snapshot = json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM images WHERE id=? AND session=?", (image_id, owner)).fetchone():
            raise HTTPException(404, "Photo unavailable")
        existing = c.execute(
            "SELECT id, session, payload FROM products LEFT JOIN agent_submission_snapshots "
            "ON product=id WHERE approval=?", (approval_id,),
        ).fetchone()
        if existing:
            if existing["session"] != owner or existing["payload"] != snapshot:
                raise HTTPException(409, "Approval does not match this listing")
            product_id = existing["id"]
        else:
            product_id = new_id()
            c.execute(
                "INSERT INTO products(id,session,market,title,description,image,status,approval) "
                "VALUES(?,?,?,?,?,?,'approved',?)",
                (product_id, owner, market, title, description, image_id, approval_id),
            )
            c.execute("INSERT INTO agent_submission_snapshots VALUES(?,?)", (product_id, snapshot))
        receipt = _submit_listing(c, product_id, owner, approval_id)
        return {"success": True, "listing_id": product_id, **receipt}
