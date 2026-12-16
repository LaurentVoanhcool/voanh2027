from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from . import config

_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS api_keys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    api_key TEXT NOT NULL,
    label TEXT DEFAULT '',
    rpm_limit INTEGER NOT NULL DEFAULT 10,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS key_stats (
    key_id INTEGER PRIMARY KEY,
    requests_total INTEGER NOT NULL DEFAULT 0,
    requests_ok INTEGER NOT NULL DEFAULT 0,
    requests_fail INTEGER NOT NULL DEFAULT 0,
    tokens_total INTEGER NOT NULL DEFAULT 0,
    last_used TEXT
);
CREATE TABLE IF NOT EXISTS campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question TEXT NOT NULL,
    target INTEGER NOT NULL,
    words INTEGER NOT NULL,
    options TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'queued',
    phase TEXT NOT NULL DEFAULT 'recrutement',
    style_bible TEXT,
    blacklist TEXT,
    allocation TEXT,
    titre_revue TEXT,
    edito TEXT,
    audit TEXT,
    research TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at TEXT
);
CREATE TABLE IF NOT EXISTS images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id),
    section TEXT NOT NULL DEFAULT 'couverture',
    path TEXT NOT NULL,
    prompt TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS experts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id),
    name TEXT NOT NULL,
    domain TEXT NOT NULL,
    angle TEXT NOT NULL DEFAULT '',
    justification TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS variables (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id),
    name TEXT NOT NULL,
    value TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    updated_by TEXT NOT NULL DEFAULT 'PLANIFICATEUR',
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS outline (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id),
    n INTEGER NOT NULL,
    title TEXT NOT NULL,
    angle TEXT NOT NULL DEFAULT '',
    subquestion TEXT NOT NULL DEFAULT '',
    theory TEXT NOT NULL DEFAULT '',
    example TEXT NOT NULL DEFAULT '',
    section_type TEXT NOT NULL DEFAULT 'constat',
    UNIQUE(campaign_id, n)
);
CREATE TABLE IF NOT EXISTS texts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id),
    n INTEGER NOT NULL,
    title TEXT NOT NULL,
    expert TEXT NOT NULL DEFAULT '',
    content TEXT DEFAULT '',
    summary TEXT DEFAULT '',
    fil TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    score REAL,
    subscores TEXT DEFAULT '',
    note TEXT,
    sources TEXT DEFAULT '',
    claims TEXT DEFAULT '',
    similarity REAL,
    attempts INTEGER NOT NULL DEFAULT 0,
    flagged INTEGER NOT NULL DEFAULT 0,
    claims_checked INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(campaign_id, n)
);
CREATE TABLE IF NOT EXISTS registre (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id),
    family TEXT NOT NULL,
    value TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(campaign_id, family, value)
);
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id),
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    keywords TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS qcm (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id),
    phase TEXT NOT NULL,
    idx INTEGER NOT NULL,
    question TEXT NOT NULL,
    options TEXT NOT NULL,
    answer TEXT,
    UNIQUE(campaign_id, phase, idx)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id),
    ts TEXT NOT NULL DEFAULT (datetime('now')),
    agent TEXT NOT NULL,
    level TEXT NOT NULL DEFAULT 'info',
    message TEXT NOT NULL
);
"""


def connect() -> sqlite3.Connection:
    conn = getattr(_local, "conn", None)
    if conn is None:
        Path(config.DATA_DIR).mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(config.DB_PATH), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        try:
            conn.execute("ALTER TABLE campaigns ADD COLUMN research TEXT")
        except sqlite3.OperationalError:
            pass
        conn.commit()
        _local.conn = conn
    return conn


def db() -> sqlite3.Connection:
    return connect()


def log_event(campaign_id: int, agent: str, message: str, level: str = "info") -> None:
    db().execute(
        "INSERT INTO events(campaign_id, agent, level, message) VALUES (?, ?, ?, ?)",
        (campaign_id, agent, level, message),
    )
    db().commit()
