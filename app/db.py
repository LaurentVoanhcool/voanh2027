"""Base SQLite : schéma, migrations légères, seed des styles et presets."""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from .config import DB_PATH, DEFAULT_SETTINGS, ensure_dirs

_local = threading.local()


def db() -> sqlite3.Connection:
    conn = getattr(_local, "conn", None)
    if conn is None:
        ensure_dirs()
        conn = sqlite3.connect(DB_PATH, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        _local.conn = conn
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    email TEXT UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    profile_json TEXT DEFAULT '{}',
    onboarding_done INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS api_keys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id),
    label TEXT,
    api_key TEXT NOT NULL,
    active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now')),
    UNIQUE(api_key)
);
CREATE TABLE IF NOT EXISTS key_stats (
    key_id INTEGER PRIMARY KEY REFERENCES api_keys(id),
    requests_total INTEGER DEFAULT 0,
    requests_ok INTEGER DEFAULT 0,
    requests_fail INTEGER DEFAULT 0,
    tokens_total INTEGER DEFAULT 0,
    images_total INTEGER DEFAULT 0,
    fail_streak INTEGER DEFAULT 0,
    quarantined_until REAL DEFAULT 0,
    last_used TEXT
);
CREATE TABLE IF NOT EXISTS request_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key_id INTEGER,
    kind TEXT,
    model TEXT,
    ok INTEGER,
    latency_ms INTEGER,
    tokens INTEGER DEFAULT 0,
    error TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS drawers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    summary TEXT DEFAULT '',
    lessons_json TEXT DEFAULT '[]',
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    drawer_id INTEGER NOT NULL REFERENCES drawers(id),
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    kind TEXT DEFAULT 'text',
    meta_json TEXT DEFAULT '{}',
    score INTEGER,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS agents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    role TEXT DEFAULT 'worker',
    persona TEXT DEFAULT '',
    model TEXT,
    drawer_id INTEGER REFERENCES drawers(id),
    active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS blocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    lang TEXT DEFAULT 'html',
    template TEXT NOT NULL,
    variables_json TEXT DEFAULT '[]',
    version INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS image_styles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    prompt TEXT NOT NULL,
    active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS image_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    drawer_id INTEGER,
    prompt TEXT NOT NULL,
    style_slug TEXT,
    size TEXT DEFAULT '1024x1024',
    total INTEGER NOT NULL,
    done INTEGER DEFAULT 0,
    failed INTEGER DEFAULT 0,
    status TEXT DEFAULT 'pending',
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER REFERENCES image_jobs(id),
    user_id INTEGER NOT NULL,
    prompt TEXT NOT NULL,
    style_slug TEXT,
    model TEXT,
    file_path TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS presets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,
    slug TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    config_json TEXT DEFAULT '{}',
    UNIQUE(category, slug)
);
CREATE TABLE IF NOT EXISTS evolution_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


def init_db() -> None:
    conn = db()
    conn.executescript(SCHEMA)
    _migrate(conn)
    for k, v in DEFAULT_SETTINGS.items():
        conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (k, v))
    seed_styles(conn)
    seed_presets(conn)
    conn.commit()


def _migrate(conn: sqlite3.Connection) -> None:
    """Migrations légères : colonnes ajoutées si absentes."""
    migrations = [
        ("drawers", "temperature", "REAL"),
        ("drawers", "model", "TEXT"),
        ("drawers", "persona", "TEXT"),
        ("drawers", "auto_image", "INTEGER DEFAULT 0"),
        ("evolution_log", "drawer_id", "INTEGER"),
        ("evolution_log", "status", "TEXT DEFAULT 'proposed'"),
    ]
    for table, column, coltype in migrations:
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        if column not in cols:
            try:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {coltype}")
            except sqlite3.OperationalError:
                pass


def seed_styles(conn: sqlite3.Connection) -> None:
    styles_path = Path(__file__).parent / "styles_seed.json"
    if not styles_path.exists():
        return
    styles = json.loads(styles_path.read_text(encoding="utf-8"))
    for s in styles:
        conn.execute(
            "INSERT OR IGNORE INTO image_styles(slug, name, prompt) VALUES (?, ?, ?)",
            (s["slug"], s["name"], s["prompt"]),
        )


def seed_presets(conn: sqlite3.Connection) -> None:
    presets_path = Path(__file__).parent / "presets_seed.json"
    if not presets_path.exists():
        return
    presets = json.loads(presets_path.read_text(encoding="utf-8"))
    for p in presets:
        conn.execute(
            "INSERT OR IGNORE INTO presets(category, slug, name, description, config_json)"
            " VALUES (?, ?, ?, ?, ?)",
            (p["category"], p["slug"], p["name"], p.get("description", ""),
             json.dumps(p.get("config", {}), ensure_ascii=False)),
        )
