from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
MEDIA_DIR = BASE_DIR / "media"
DB_PATH = DATA_DIR / "sociov1.db"

AGNES_BASE = os.environ.get("SOCIOV1_AGNES_BASE", "https://apihub.agnes-ai.com/v1")
TEXT_MODEL = os.environ.get("SOCIOV1_TEXT_MODEL", "agnes-3.0-flash")
TEXT_MODEL_FALLBACK = os.environ.get("SOCIOV1_TEXT_MODEL_FALLBACK", "agnes-2.5-flash")

RPM_WINDOW_SECONDS = 60.0
DEFAULT_RPM_PER_KEY = 10
MAX_PARALLEL_PER_KEY = 1
FAIL_QUARANTINE_SECONDS = 120.0
FAIL_STREAK_LIMIT = 3

REQUEST_TIMEOUT = 180.0
PLANNER_BATCH = 25
DEFAULT_TARGET = 200
DEFAULT_WORDS = 500

THEME = (
    "changement climatique, justice environnementale et actions urgentes à mener"
)

ANTI_MECHANICAL_RULES = (
    "INTERDITS absolus : « En conclusion », « Il est important de noter », "
    "« Dans cet article », « il convient de », les listes à puces, les titres "
    "génériques du type « Introduction », toute tournure de rapport administratif, "
    "les rafales d'injonctions (« sortez », « reprenez », « fuyez ») et le pathos "
    "saturé. STYLE voulu : presse d'enquête — phrases nettes, images concrètes, "
    "ton critique mais argumenté. Rigueur sociologique : un théoricien cité doit "
    "être expliqué en une phrase et servir l'argument ; toute statistique doit "
    "être réelle ou reformulée avec prudence."
)
