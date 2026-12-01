"""Synthetic transaction tools and transactional dispute writes."""
import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCHEMA = """
CREATE TABLE IF NOT EXISTS disputes (
    id INTEGER PRIMARY KEY,
    tx_id TEXT UNIQUE NOT NULL,
    queue TEXT NOT NULL,
    revision INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS actions (
    thread TEXT PRIMARY KEY,
    dispute_id INTEGER NOT NULL REFERENCES disputes(id),
    operation TEXT NOT NULL,
    note TEXT NOT NULL,
    approved_draft TEXT NOT NULL
);
"""


class ToolUnavailable(Exception):
    """A transient lookup could not be completed."""


class StaleDraft(Exception):
    """The case changed between reading it and approval."""


class Sandbox:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.database = self.directory / "disputes.sqlite3"
        rows = json.loads((ROOT / "transactions.json").read_text(encoding="utf-8-sig"))
        self.transactions = {row["id"]: row for row in rows}
        with self.connect() as db:
            db.executescript(SCHEMA)
            db.executemany(
                "INSERT OR IGNORE INTO disputes(tx_id, queue, revision) VALUES (?, 'Fraud Operations', 1)",
                [(row["id"],) for row in rows if row["existing_case"]],
            )

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.database, timeout=10)) as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.row_factory = sqlite3.Row
            with db:
                yield db

    @contextmanager
    def command_lock(self):
        # A separate DB serializes CLI commands while checkpoints and sandbox writes
        # use their own connections. SQLite releases the lock if the process exits.
        with closing(sqlite3.connect(self.directory / "commands.sqlite3", timeout=10)) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield

    def lookup(self, tx_id, attempt):
        row = self.transactions.get(tx_id)
        if row is None:
            return None
        if attempt <= row["failed_attempts"]:
            raise ToolUnavailable("Synthetic transaction service timed out")
        return {key: row[key] for key in ("id", "rail", "status", "amount_cents", "currency", "date")}

    @staticmethod
    def _case(db, tx_id):
        row = db.execute(
            "SELECT id, queue, revision FROM disputes WHERE tx_id = ?", (tx_id,)
        ).fetchone()
        return dict(row) if row else None

    def existing_case(self, tx_id):
        with self.connect() as db:
            return self._case(db, tx_id)

    def commit(self, thread, draft, note):
        encoded = json.dumps(draft, sort_keys=True, ensure_ascii=False)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute(
                "SELECT dispute_id, operation, note, approved_draft FROM actions WHERE thread = ?",
                (thread,),
            ).fetchone()
            if prior:
                if prior["approved_draft"] != encoded or prior["note"] != note:
                    raise StaleDraft("This intake already has a different recorded approval.")
                return {"case_id": prior["dispute_id"], "operation": prior["operation"]}
            current = self._case(db, draft["transaction"]["id"])
            if current != draft["existing_case"]:
                raise StaleDraft("The dispute record changed after review. Start a fresh intake.")
            if current:
                case_id = current["id"]
                db.execute("UPDATE disputes SET revision = revision + 1 WHERE id = ?", (case_id,))
                operation = "append_evidence"
            else:
                cursor = db.execute(
                    "INSERT INTO disputes(tx_id, queue, revision) VALUES (?, ?, 1)",
                    (draft["transaction"]["id"], draft["queue"]),
                )
                case_id, operation = cursor.lastrowid, "create_case"
            db.execute(
                "INSERT INTO actions VALUES (?, ?, ?, ?, ?)",
                (thread, case_id, operation, note, encoded),
            )
            return {"case_id": case_id, "operation": operation}

    def audit(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT thread, dispute_id, operation, note FROM actions ORDER BY rowid"
            )]

