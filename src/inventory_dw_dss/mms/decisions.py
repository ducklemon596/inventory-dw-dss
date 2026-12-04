"""Saved manager decisions in a local SQLite file.

A session stores the full plan (configuration, items, metadata) and one decision per line:
approved with a quantity, rejected, or still pending, plus a free-text note. The same file keeps
who saved each session, the shelf transfers done by counter staff and the order policy the owner
set for the purchaser, so every model result that led to an action can be traced back.
"""
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import sqlite3
from uuid import uuid4

from .schemas import MMSError, to_dict

STATUSES = ("pending", "approved", "rejected")


@dataclass(frozen=True)
class Decision:
    sku_id: str
    status: str = "pending"
    quantity: int | None = None   # approved quantity; may differ from the suggestion
    note: str = ""


class DecisionStore:
    def __init__(self, path):
        self.path = str(path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    analysis_date TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    plan_json TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS decisions (
                    session_id TEXT NOT NULL REFERENCES sessions(session_id),
                    sku_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    quantity INTEGER,
                    note TEXT NOT NULL,
                    PRIMARY KEY (session_id, sku_id));
                CREATE TABLE IF NOT EXISTS transfers (
                    transfer_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    analysis_date TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    sku_id TEXT NOT NULL,
                    product_name TEXT,
                    quantity REAL NOT NULL,
                    suggested REAL,
                    note TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS drafts (
                    username TEXT PRIMARY KEY,
                    updated_at TEXT NOT NULL,
                    config_json TEXT NOT NULL,
                    decisions_json TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS policy_settings (
                    policy_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    settings_json TEXT NOT NULL,
                    note TEXT NOT NULL);
            """)
            columns = {r[1] for r in db.execute("PRAGMA table_info(sessions)")}
            if "created_by" not in columns:
                db.execute("ALTER TABLE sessions ADD COLUMN created_by TEXT")

    def save(self, plan, decisions, created_by=None):
        skus = {i.sku_id for i in plan.items}
        for d in decisions:
            if d.sku_id not in skus or d.status not in STATUSES:
                raise MMSError(f"Invalid decision for {d.sku_id}")
            if d.status == "approved" and (type(d.quantity) is not int or d.quantity < 0):
                raise MMSError(f"Approved quantity for {d.sku_id} must be a nonnegative integer")
        session_id = str(uuid4())
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO sessions (session_id, analysis_date, created_at, plan_json, created_by) "
                       "VALUES (?, ?, ?, ?, ?)",
                       (session_id, str(plan.config.analysis_date), _now(),
                        json.dumps(to_dict(plan), ensure_ascii=False), created_by))
            db.executemany("INSERT INTO decisions VALUES (?, ?, ?, ?, ?)",
                           [(session_id, d.sku_id, d.status, d.quantity if d.status == "approved" else None, d.note)
                            for d in decisions])
        return session_id

    def sessions(self):
        """Newest first: id, analysis date, creation time, approved line count and author."""
        with closing(sqlite3.connect(self.path)) as db:
            return [dict(session_id=r[0], analysis_date=r[1], created_at=r[2], approved=r[3], created_by=r[4])
                    for r in db.execute(
                "SELECT s.session_id, s.analysis_date, s.created_at, "
                "count(d.sku_id) FILTER (WHERE d.status = 'approved'), s.created_by "
                "FROM sessions s LEFT JOIN decisions d USING (session_id) "
                "GROUP BY s.session_id ORDER BY s.created_at DESC")]

    def load(self, session_id):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT plan_json FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
            if row is None:
                raise MMSError("Unknown decision session")
            decisions = {r[0]: Decision(*r) for r in db.execute(
                "SELECT sku_id, status, quantity, note FROM decisions WHERE session_id = ?", (session_id,))}
        return json.loads(row[0]), decisions

    def save_transfers(self, analysis_date, created_by, lines):
        """Record shelf refills: [{sku_id, product_name, quantity, suggested, note}]."""
        rows = []
        for line in lines:
            qty = line.get("quantity")
            if isinstance(qty, bool) or not isinstance(qty, (int, float)) or qty <= 0:
                raise MMSError(f"Transfer quantity for {line.get('sku_id')} must be positive")
            rows.append((str(analysis_date), _now(), created_by, str(line["sku_id"]), line.get("product_name"),
                         float(qty), line.get("suggested"), str(line.get("note", ""))[:500]))
        if not rows:
            raise MMSError("No transfer lines to save")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executemany("INSERT INTO transfers (analysis_date, created_at, created_by, sku_id, product_name, "
                           "quantity, suggested, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
        return len(rows)

    def undo_transfer(self, analysis_date, created_by, sku_id):
        """Remove the latest transfer this user recorded for the product on that date."""
        with closing(sqlite3.connect(self.path)) as db, db:
            row = db.execute("SELECT transfer_id FROM transfers WHERE analysis_date = ? AND created_by = ? "
                             "AND sku_id = ? ORDER BY transfer_id DESC LIMIT 1",
                             (str(analysis_date), created_by, sku_id)).fetchone()
            if row:
                db.execute("DELETE FROM transfers WHERE transfer_id = ?", row)
        return bool(row)

    def transfers(self, limit=50, analysis_date=None):
        sql = ("SELECT analysis_date, created_at, created_by, sku_id, product_name, quantity, suggested, note "
               "FROM transfers")
        args = ()
        if analysis_date:
            sql += " WHERE analysis_date = ?"
            args = (str(analysis_date),)
        sql += " ORDER BY transfer_id DESC LIMIT ?"
        with closing(sqlite3.connect(self.path)) as db:
            keys = ("analysis_date", "created_at", "created_by", "sku_id", "product_name", "quantity",
                    "suggested", "note")
            return [dict(zip(keys, r)) for r in db.execute(sql, args + (int(limit),))]

    def save_draft(self, username, config, decisions):
        """Unsaved work of one user: the plan settings and {sku: {status, qty, note}}. One draft per user."""
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO drafts (username, updated_at, config_json, decisions_json) VALUES (?, ?, ?, ?) "
                       "ON CONFLICT(username) DO UPDATE SET updated_at = excluded.updated_at, "
                       "config_json = excluded.config_json, decisions_json = excluded.decisions_json",
                       (username, _now(), json.dumps(to_dict(config), ensure_ascii=False),
                        json.dumps(decisions, ensure_ascii=False)))

    def load_draft(self, username):
        with closing(sqlite3.connect(self.path)) as db:
            r = db.execute("SELECT updated_at, config_json, decisions_json FROM drafts WHERE username = ?",
                           (username,)).fetchone()
        if r is None:
            return None
        return {"updated_at": r[0], "config": json.loads(r[1]), "decisions": json.loads(r[2])}

    def clear_draft(self, username):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM drafts WHERE username = ?", (username,))

    def set_policy(self, settings, created_by, note=""):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO policy_settings (created_at, created_by, settings_json, note) VALUES (?, ?, ?, ?)",
                       (_now(), created_by, json.dumps(settings, ensure_ascii=False), str(note)[:500]))
        return self.policy()

    def policy(self):
        """Latest owner policy or None."""
        with closing(sqlite3.connect(self.path)) as db:
            r = db.execute("SELECT created_at, created_by, settings_json, note FROM policy_settings "
                           "ORDER BY policy_id DESC LIMIT 1").fetchone()
        if r is None:
            return None
        return {"created_at": r[0], "created_by": r[1], "settings": json.loads(r[2]), "note": r[3]}


def _now():
    return datetime.now(timezone.utc).isoformat()
