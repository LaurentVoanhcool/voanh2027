from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "sociov2.db"

AGNES_BASE = os.environ.get("SOCIOV1_AGNES_BASE", "https://apihub.agnes-ai.com/v1")
TEXT_MODEL = os.environ.get("SOCIOV1_TEXT_MODEL", "agnes-3.0-flash")
TEXT_MODEL_FALLBACK = os.environ.get("SOCIOV1_TEXT_MODEL_FALLBACK", "agnes-2.5-flash")
IMAGE_MODEL = os.environ.get("SOCIOV1_IMAGE_MODEL", "agnes-image-2.5-flash")
MEDIA_DIR = Path(os.environ.get("SOCIOV1_MEDIA", str(BASE_DIR / "media")))
MEDIA_DIR.mkdir(parents=True, exist_ok=True)

MIN_WORDS = 350
RESEARCH_QUERIES = 6
RESEARCH_TIMEOUT = 25.0
REFUSAL_MARKERS = ["je ne peux pas", "impossible de produire", "impossible de générer",
                   "aucun texte", "en tant qu'ia", "en tant qu'assistant"]

RPM_WINDOW_SECONDS = 60.0
DEFAULT_RPM_PER_KEY = 10
MAX_PARALLEL_PER_KEY = 1
FAIL_QUARANTINE_SECONDS = 120.0
FAIL_STREAK_LIMIT = 3
REQUEST_TIMEOUT = 180.0
CALL_ROUNDS = 3
CALL_ROUND_DELAY = 10.0
LLM_RETRIES = 3
RETRY_DELAY = 8.0
IMAGE_ROUNDS = 2

DEFAULT_TARGET = 200
DEFAULT_WORDS = 500
PLANNER_BATCH = 25
REWRITE_THRESHOLD = 7.0
FLAG_THRESHOLD = 5.5
SIMILARITY_WARN = 0.60

REGISTRE_FAMILIES = ["arguments", "exemples", "statistiques", "references", "metaphores"]
REDUNDANCY_BUDGET = 3
REGISTRE_PROMPT_SIZE = 15

SOURCES_TIMEOUT = 20.0
SOURCES_MAX_PER_KIND = 4
SOURCES_KINDS = ["duckduckgo", "arxiv", "pubmed", "wikipedia", "crossref"]
SOURCES_USER_AGENT = "SOCIOV1/2.0 (centre de recherche local; contact: local)"

SECTION_TYPES = ["constat", "mecanisme", "terrain", "acteurs", "conflit", "solution"]

DOMAINS = [
    ("sociologie", "sociologie générale, rapports sociaux"),
    ("science-politique", "science politique, mouvements sociaux"),
    ("droit-environnement", "droit de l'environnement, contentieux climatique"),
    ("economie-attention", "économie de l'attention, plateformes"),
    ("anthropo-numerique", "anthropologie du numérique"),
    ("journalisme", "journalisme d'investigation"),
    ("specialiste-tiktok", "étude des plateformes, TikTok, algorithmes"),
    ("influenceur", "création de contenu, économie des créateurs"),
    ("militant-climat", "militantisme climatique, désobéissance civile"),
    ("pacifisme", "mouvements pacifistes, non-violence"),
    ("asso-humaniste", "ONG, action humanitaire, associations"),
    ("dev-vibe-coding", "développement logiciel, vibe coding, IA outillée"),
    ("cybersecurite", "cybersécurité, surveillance"),
    ("cyberpunk", "cultures cyberpunk, fiction et imaginaire technique"),
    ("design-urbain", "design urbain, villes résilientes"),
    ("agronomie", "agronomie, sols, systèmes alimentaires"),
    ("sante-publique", "santé publique, épidémiologie"),
    ("psycho-travail", "psychologie du travail, burnout"),
    ("pedagogie", "éducation, pédagogie critique"),
    ("philosophie-ethique", "philosophie morale et éthique appliquée"),
    ("histoire-sociale", "histoire des mouvements sociaux"),
    ("demographie", "démographie, migrations"),
    ("geographie-critique", "géographie critique, territoires"),
    ("hydrologie", "eau, sécheresses, ressources"),
    ("energie", "énergie, transition, réseaux"),
    ("transport", "mobilité, transports"),
    ("habitat", "logement, précarité énergétique"),
    ("alimentation", "alimentation, sécurité alimentaire"),
    ("mode-consommation", "mode, consommation, obsolescence"),
    ("art-culture", "art, culture, création"),
    ("musique", "musique, scènes et contre-cultures"),
    ("sport", "sport, corps, performance"),
    ("religion", "religions, laïcité, éthiques croyantes"),
    ("migration", "migrations, exil, frontières"),
    ("genre", "genre, féminismes, rapports de sexe"),
    ("handicap", "handicap, inclusion"),
    ("vieillesse", "vieillissement, générations"),
    ("enfance-jeunesse", "enfance, jeunesse, transmission"),
    ("rural-urbain", "mondes ruraux et urbains"),
    ("industrie", "industrie, relocalisation, emploi"),
]

TYPO_NO_BREAK_BEFORE = [";", ":", "!", "?", "%", "»"]
TYPO_NO_BREAK_AFTER = ["«"]

ANTI_STYLE_RULES = (
    "INTERDITS : « En conclusion », « Il est important de noter », « il convient de », "
    "les listes à puces, les titres internes, le rapport administratif, les rafales "
    "d'injonctions, le pathos saturé, les chiffres inventés, les sources inventées. "
    "STYLE : revue de chercheurs — prose d'enquête claire, argumentée, nuancée, "
    "phrases nettes, au plus une injonction par paragraphe, au plus deux questions "
    "rhétoriques par texte, théoriciens cités uniquement expliqués et utiles (2 max)."
)

FEWSHOT = """EXEMPLE DE TON ATTENDU (bon) :
« A Bobigny, la facture d'électricité du foyer Diarra a doublé en trois hivers.
La mère de famille note les heures de coupure sur un cahier d'école : le relevé
d'un chercheur de terrain, pas le témoignage d'un bulletin. Selon le rapport du
Haut-Commissaire à l'énergie de 2024, 20 % des ménages français sont en
précarité énergétique — Bourdieu appellerait cette statistique une violence
symbolique rendue lisible : la règle de calcul du tarif pénalise exactement
ceux qui ne peuvent pas avancer leur paiement. »

EXEMPLE DE TON REFUSÉ (mauvais) :
« Vous devez absolument ouvrir les yeux ! Les géants du web vous exploitent,
vous n'êtes qu'un ouvrier de la dopamine ! Il est important de noter que tout
cela est inacceptable ! Il faut réagir ! Sortez du système maintenant ! »"""
