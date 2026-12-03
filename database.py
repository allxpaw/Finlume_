
import json
import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("FINLUME_DB_PATH", BASE_DIR / "finlume.sqlite3"))
LEGACY_DATA_PATH = Path(os.environ.get("MONEY_QUEST_FILE", BASE_DIR / "data.json"))
EMPTY_DATA = {"start_balance": 0, "operations": [], "goals": [], "payments": []}


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


def initialize():
    with connect() as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL COLLATE NOCASE UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS user_projects (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            data_json TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")


def _legacy_data_for_first_user(conn):
    """Import the old shared JSON once, only into the first account created."""
    users_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if users_count != 0 or not LEGACY_DATA_PATH.exists():
        return EMPTY_DATA.copy()
    try:
        with LEGACY_DATA_PATH.open("r", encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, dict):
            return EMPTY_DATA.copy()
        # Validate the expected top-level structure; never import arbitrary shapes.
        for key, default in EMPTY_DATA.items():
            data.setdefault(key, default.copy() if isinstance(default, list) else default)
        return data
    except (OSError, json.JSONDecodeError, TypeError):
        return EMPTY_DATA.copy()


def create_user(username, password_hash):
    """Create account and its private project in one transaction."""
    with connect() as conn:
       
        conn.execute("BEGIN IMMEDIATE")
        data = _legacy_data_for_first_user(conn)
        cursor = conn.execute(
            "INSERT INTO users(username, password_hash) VALUES (?, ?)",
            (username, password_hash),
        )
        user_id = cursor.lastrowid
        conn.execute(
            "INSERT INTO user_projects(user_id, data_json) VALUES (?, ?)",
            (user_id, json.dumps(data, ensure_ascii=False)),
        )
        return user_id


def get_user_by_username(username):
    with connect() as conn:
        row = conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ? COLLATE NOCASE",
            (username,),
        ).fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id):
    with connect() as conn:
        row = conn.execute("SELECT id, username FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def load_project(user_id):
    with connect() as conn:
        row = conn.execute(
          
            (user_id,),
        ).fetchone()
    if row is None:
        raise PermissionError("Пользователь не найден или проект недоступен.")
    try:
        data = json.loads(row["data_json"])
    except json.JSONDecodeError:
        data = EMPTY_DATA.copy()
    for key, default in EMPTY_DATA.items():
        data.setdefault(key, default.copy() if isinstance(default, list) else default)
    return data


def save_project(user_id, data):
    payload = json.dumps(data, ensure_ascii=False)
    with connect() as conn:
        cursor = conn.execute(
            (payload, user_id),
        )
        if cursor.rowcount != 1:
            raise PermissionError("Не удалось сохранить проект: аккаунт не найден.")
