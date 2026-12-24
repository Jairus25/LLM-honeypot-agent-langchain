# layer4_agent/app/memory/sqlite_store.py
from contextlib import closing
import sqlite3
import json
import os
from datetime import datetime

DB_PATH = os.getenv(
    "SQLITE_DB_PATH",
    os.path.join(os.path.dirname(__file__), "honeypot_conversations.db"),
)


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _column_exists(cursor, table: str, column: str) -> bool:
    cursor.execute(f"PRAGMA table_info({table})")
    return any(row["name"] == column for row in cursor.fetchall())


def initialize_db():
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS web_users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'user',
        created_at TEXT NOT NULL
    )
""")
    cursor.execute("""
      CREATE TABLE IF NOT EXISTS user_telegram_configs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        api_id INTEGER NOT NULL,
        api_hash TEXT NOT NULL,
        phone TEXT NOT NULL,
        is_active INTEGER DEFAULT 0,
        FOREIGN KEY(user_id) REFERENCES web_users(id)
      )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversation (
            session_id TEXT PRIMARY KEY,
            phone_number TEXT,
            channel TEXT DEFAULT 'telegram',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversation_turns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            turn_number INTEGER NOT NULL,
            sender TEXT NOT NULL,
            message TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            p_scam REAL DEFAULT 0.0,
            channel TEXT DEFAULT 'telegram',
            phone_number TEXT
        )
    """)

    for column in ("original_text", "reviewed_language", "verdict", "detected_language"):
        if not _column_exists(cursor,"conversation_turns",column):
            cursor.execute(f"ALTER TABLE conversation_turns ADD COLUMN {column} TEXT")

    if not _column_exists(cursor, "conversation_turns", "phone_number"):
        cursor.execute("ALTER TABLE conversation_turns ADD COLUMN phone_number TEXT")
        print("[SQLite]: Migrated conversation_turns -> added phone_number column.")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS intelligence_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL UNIQUE,
            report_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()
    print("[SQLite]: Database initialized.")


def upsert_conversation(session_id: str, phone_number: str = None, channel: str = "telegram"):
    conn = get_connection()
    cursor = conn.cursor()
    now = datetime.now().isoformat()
    cursor.execute("SELECT phone_number FROM conversation WHERE session_id = ?", (session_id,))
    row = cursor.fetchone()

    if row is None:
        cursor.execute("""
            INSERT INTO conversation (session_id, phone_number, channel, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
        """, (session_id, phone_number, channel, now, now))
    else:
        new_phone = phone_number if phone_number else row["phone_number"]
        cursor.execute("""
            UPDATE conversation SET phone_number = ?, updated_at = ?
            WHERE session_id = ?
        """, (new_phone, now, session_id))

    conn.commit()
    conn.close()


def record_incoming(session_id, text, phone):
    """Record the original before translation or model inference can fail."""
    with closing(get_connection()) as db, db:
        return db.execute("""
            INSERT INTO conversation_turns
            (session_id, turn_number, sender, message, timestamp, p_scam, channel, phone_number, original_text)
            SELECT ?, COALESCE(MAX(turn_number),0)+1, 'scammer', ?, ?, NULL, 'telegram', ?, ?
            FROM conversation_turns WHERE session_id=?
        """, (session_id, text, datetime.now().isoformat(), phone, text, session_id)).lastrowid


def update_incoming(session_id, turn_id, text, language, score=None):
    with closing(get_connection()) as db, db:
        return db.execute("""
            UPDATE conversation_turns SET message=?, detected_language=?, p_scam=?
            WHERE id=? AND session_id=? AND channel='telegram' AND sender='scammer'
        """, (text, language, score, turn_id, session_id)).rowcount


def save_turn(session_id: str, turn_number: int, sender: str, message: str,
              p_scam: float = 0.0, channel: str = "telegram", phone_number: str = None,
              original_text=None, detected_language=None):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO conversation_turns 
        (session_id, turn_number, sender, message, timestamp, p_scam, channel, phone_number, original_text, detected_language)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (session_id, turn_number, sender, message, datetime.now().isoformat(), p_scam, channel, phone_number, original_text, detected_language))
    conn.commit()
    conn.close()


def get_conversation(session_id: str) -> list:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM conversation_turns 
        WHERE session_id = ?
          AND (sender = 'scammer' OR message NOT LIKE '[Ingress Log]:%')
        ORDER BY turn_number ASC, id ASC
    """, (session_id,))
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return rows


def save_report(session_id: str, report: dict):
    from report_archive import begin, transaction
    with transaction() as db:
        db.execute("""INSERT OR REPLACE INTO intelligence_reports (session_id, report_json, created_at)
                    VALUES (?, ?, ?)""", (session_id, json.dumps(report), datetime.now().isoformat()))
        return begin(db, report, "live")


def get_report(session_id: str) -> dict:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT report_json FROM intelligence_reports WHERE session_id = ?", (session_id,))
    row = cursor.fetchone()
    conn.close()
    return json.loads(row["report_json"]) if row else None


initialize_db()
