"""VOANH 2027 — configuration centrale.

Toutes les valeurs par défaut sont surchargeables dans l'Admin (table settings).
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
MEDIA_DIR = BASE_DIR / "media"
LOGS_DIR = BASE_DIR / "logs"

DB_PATH = DATA_DIR / "voanh2027.db"

# --- Protocole Agnes AI (issu des sources ArtForge de Laurent Voanh) ---
AGNES_BASE = "https://apihub.agnes-ai.com/v1"
AGNES_CHAT_URL = AGNES_BASE + "/chat/completions"
AGNES_IMAGE_URL = AGNES_BASE + "/images/generations"

AGNES_TEXT_MODEL = "agnes-3.0-flash"
AGNES_TEXT_MODEL_FALLBACK = "agnes-2.5-flash"
AGNES_IMAGE_MODEL = "agnes-image-2.5-flash"
AGNES_IMAGE_MODEL_FALLBACKS = [
    "agnes-image-2.5-flash",
    "agnes-image-2.1-flash",
    "agnes-image-2.0-flash",
]

MAX_KEYS = 10
MAX_PARALLEL_PER_KEY = 1
MAX_QUEUE_ATTEMPTS = 10
MAX_FAIL_BEFORE_QUARANTINE = 5
CHAT_TIMEOUT = 90
IMAGE_TIMEOUT = 180
RPM_WINDOW_SECONDS = 60

# --- Paramètres par défaut (éditables dans l'Admin) ---
DEFAULT_SETTINGS = {
    "port": "8000",
    "lang": "fr",
    "context_max_chars": "800",
    "memory_chars": "1200",
    "summarize_every": "12",
    "default_temperature": "0.7",
    "max_workers": "5",
    "bulk_wave_size": "10",
    "bulk_max_jobs": "400",
    "hyper_boost_passes": "2",
    "auto_image_mode": "0",
    "score_threshold": "7",
    "block_size": "1500",
    "supervisor_every": "5",
    "ui_theme": "cyberpunk-dark",
    "onboarding_done_default": "0",
}


def ensure_dirs() -> None:
    for d in (DATA_DIR, MEDIA_DIR, LOGS_DIR, MEDIA_DIR / "images"):
        d.mkdir(parents=True, exist_ok=True)


def get_setting(conn, key: str, default: str | None = None) -> str:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    if row:
        return row[0]
    return DEFAULT_SETTINGS.get(key, default if default is not None else "")


def get_int_setting(conn, key: str, fallback: int) -> int:
    try:
        return int(get_setting(conn, key, str(fallback)))
    except (TypeError, ValueError):
        return fallback
