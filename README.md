# VOANH 2027 — Plateforme LLM multi-agent, multi-modal, multi-clé

Application locale **100 % Python** (FastAPI + SQLite) : chat LLM futuriste type HUD sci-fi,
pool de clés API Agnes AI en parallèle, mémoire par tiroir auto-apprenante, agents
maître/sous-agents, génération d'images en bulk avec styles, blocs templates à variables,
dashboards expert — **plus** `genz-html/`, un chat LLM universel en **1 seul fichier
HTML/JS sans Python**.

> « HAL 9000 a été réparé conformément aux 3 lois d'Asimov. Il n'ouvrira plus les
> portes. Il dessine des images. »

---

## Sommaire

1. [Les deux applications du repo](#1-les-deux-applications-du-repo)
2. [Installation & lancement](#2-installation--lancement)
3. [Architecture générale](#3-architecture-générale)
4. [Workflows IA multi-agents et presets](#4-workflows-ia-multi-agents-et-presets)
6. [Détail de chaque dossier et fichier](#5-détail-de-chaque-dossier-et-fichier)
6. [Base de données (schéma SQLite)](#5-base-de-données-schéma-sqlite)
7. [API HTTP (routes)](#6-api-http-routes)
8. [Configuration (table settings)](#7-configuration-table-settings)
9. [Protocole Agnes AI](#8-protocole-agnes-ai)
10. [Sécurité](#9-sécurité)
11. [20 idées pour améliorer](#10-20-idées-pour-améliorer)
12. [20 plus grands défauts et comment les réparer](#11-20-plus-grands-défauts-et-comment-les-réparer)

---

## 1. Les deux applications du repo

| | **VOANH 2027** (racine) | **genz-html** (`genz-html/`) |
|---|---|---|
| Stack | Python / FastAPI / SQLite / Jinja2 | HTML + JavaScript pur, 1 fichier |
| Backend | Serveur local obligatoire | Aucun — appels API directs du navigateur |
| Cible | PC (Windows via `.bat`) | PC + smartphone, installable en PWA |
| Clés API | En base SQLite, pool partagé + par utilisateur | En `localStorage`, 100 % local |
| Réseau | Mono-utilisateur local (multi-comptes locaux) | Réseau mondial via un repo GitHub « registre » |
| Points forts | Multi-agents, bulk d'images, dashboards, mémoire | Zéro installation, partage de profils, auto-hébergement GitHub Pages |

Les deux parlent le même protocole **OpenAI-compatible** (Agnes AI) et partagent la
même philosophie : plusieurs clés, rotation automatique, style HUD cyberpunk.

---

## 2. Installation & lancement

### Windows — 1 clic

Lancer **`voanh2027.bat`**. Il fait tout, en 6 étapes avec bannières ASCII :

0. **Téléchargement du projet** si le dossier `app/` manque (git clone ou ZIP).
1. **Détection de Python** — sinon installation silencieuse via `winget`
   (Python 3.12) ou installeur direct téléchargé depuis python.org.
2. **Environnement virtuel** `.venv`.
3. **Dépendances** — `pip install -r requirements.txt`.
4. **Base SQLite + compte admin** — `python -m app.bootstrap` (admin `laurent`,
   mot de passe par défaut `voanh2027`, **à changer immédiatement**).
5. **Lancement du serveur** — `uvicorn app.main:app --host 127.0.0.1 --port 8000`.
6. **Navigateur** — ouvre `http://localhost:8000` après 4 s.

### Linux / macOS — manuel

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=. python3 -m app.bootstrap "mon-mot-de-passe"
PYTHONPATH=. uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### genz-html — sans installation

Ouvrir `genz-html/voanh-chat.html` en double-clic. Guide complet dans
[`genz-html/README.md`](genz-html/README.md).

### Premiers pas dans l'app

1. S'inscrire (le 1ᵉʳ compte devient admin) et coller ses clés Agnes AI
   (une par ligne, autant que voulu).
2. **Onboarding** : qui êtes-vous, que faites-vous, que voulez-vous → l'IA génère
   automatiquement un tiroir principal + 2 à 4 agents adaptés à votre activité.
3. Chat, dashboard, forge d'images, blocs, admin.

---

## 3. Architecture générale

```
navigateur (HUD Jinja2 + JS vanilla + Chart.js/Alpine)
   │  fetch JSON
   ▼
FastAPI (app/main.py) ──► SQLite WAL (data/voanh2027.db)
   │                        ▲ users, sessions, api_keys, key_stats,
   │                        │ request_log, drawers, messages, agents,
   ▼                        │ blocks, image_jobs, images, presets, settings…
Dispatcher (app/dispatcher.py)
   │  pool de clés : tri par charge/RPM/échecs, quarantaine,
   │  retry/failover, continuation automatique des réponses coupées
   ▼
https://apihub.agnes-ai.com/v1   (chat/completions + images/generations)
```

Flux d'un message de chat :

`POST /api/chat` → contexte construit par `memory.build_context` (persona + profil +
résumé glissant + leçons + 12 derniers messages) → soit réponse directe
(`pattern=single`), soit pattern multi-agent (`agents.run_pattern`) → réponse
enregistrée dans `messages` → optionnel : image auto (l'IA convertit sa réponse en
prompt image), outil storyboard (images parallèles par plan) → `maybe_summarize`
programmé → JSON renvoyé au HUD qui fait le rendu avec effet typewriter.

---

## 4. Workflows IA multi-agents et presets

### 4.1 Les 6 patterns natifs (`app/agents.py`)

Sélectionnables dans le chat (sélecteur de pattern, ou via un preset). Chaque pattern
orchestre les agents actifs de l'utilisateur (`agents` table) autour d'une tâche :

| Pattern | Fonctionnement | Agents impliqués |
|---|---|---|
| `single` | Un seul appel : l'agent 1ᵉʳ (ou « VOANH ») répond directement. | 1 |
| `debate` | Chaque persona (≤ 4) argumente à tour de rôle **en construisant sur les arguments précédents** (120 mots max), puis une synthèse finale retient le meilleur. | 2–4 + Synthèse |
| `pipeline` | Sortie de chaque étape = entrée de la suivante : Rédacteur → Critique → Correcteur (ou les 3 premiers agents de l'utilisateur). | 3 en série |
| `jury` | N brouillons **en parallèle** (≤ 4), puis un « président du jury » compare, note et fusionne la meilleure réponse. | 3–4 + Jury |
| `parallel` | Jusqu'à 6 ouvriers répondent **en même temps** au même prompt (assembly `asyncio.gather`), erreurs isolées par agent. | ≤ 6 |
| `voanh` | Le pipeline complet des sources ArtForge, ci-dessous. | 7 rôles |

#### Le pipeline VOANH (`pattern=voanh`)

Issu des sources PHP ArtForge (indexV2) — c'est le pattern le plus coûteux et le plus
puissant : chaque bloc passe par 4 rôles et une note de qualité.

```
TÂCHE UTILISATEUR
 └─► PLANIFICATEUR ── découpe la tâche en blocs JSON numérotés et indépendants (≤ 8)
       └─► pour CHAQUE bloc :
             ├─ OUVRIERS en parallèle : Analyste · Rédacteur · Critique · Synthétiseur
             │    (≤ max_workers, sortie ≤ block_size caractères)
             ├─ SYNTHÉTISEUR ── fusionne les versions ouvrières en un texte optimal
             └─ VÉRIFICATEUR ── note 0–10 (format strict « SCORE: n / COMMENTAIRE: … »)
 └─► assemblage des blocs (tri par id)
       └─► ACCÉLÉRATEUR × hyper_boost_passes ── densité, style, précision, sans perte
 └─► réponse finale + score moyen (avg_score) affiché dans le HUD
```

Paramètres pilotables (Admin → settings) : `max_workers` (5), `block_size` (1500),
`hyper_boost_passes` (2), `score_threshold` (7).

### 4.2 Presets « agent » — 16 frameworks réimplémentés

Seedés dans la table `presets` (`app/presets_seed.json`) et sélectionnables dans le
chat. Chaque preset **réimplémente l'esprit** d'un framework connu avec les patterns
natifs ci-dessus (aucune dépendance externe) :

| Preset | Inspiré de | Pattern mappé | Idée |
|---|---|---|---|
| `langgraph` | LangChain — LangGraph | `pipeline` | Workflows en graphes dirigés, contrôle fin des états (nœuds/arêtes, checkpoints). |
| `autogen` | Microsoft — AutoGen | `debate` | Agents qui se parlent en groupes, décisions collectives. |
| `crewai` | CrewAI | `pipeline` | Crews avec rôles, objectifs et tâches séquencées. |
| `openai-agents` | OpenAI Agents SDK | `pipeline` | Transferts de contrôle (handoffs) et gardes-fous. |
| `smolagents` | HuggingFace — smolagents | `single` | Agents minimalistes qui agissent en écrivant du code. |
| `agentscope` | ModelScope — AgentScope | `parallel` | Pipelines par messages distribués, tolérants aux pannes. |
| `agno` | Agno | `single` | Agents rapides avec outils et mémoire. |
| `pydantic-ai` | Pydantic AI | `single` | Réponses structurées et typées, validées. |
| `metagpt` | MetaGPT | `voanh` | « Société logicielle » : PM, architecte, ingénieurs (SOP complètes). |
| `dify` | Dify | `pipeline` | Chaînes d'agents configurables en visuel. |
| `deerflow` *expérimental* | ByteDance — DeerFlow | `voanh` | Recherche approfondie multi-agents. |
| `a2a` *expérimental* | Google — protocole A2A | `parallel` | Agent-to-Agent, interopérabilité ouverte. |
| `mcp` *expérimental* | Model Context Protocol | `single` | Outils standardisés exposés au modèle. |
| `superagi` *expérimental* | SuperAGI | `voanh` | Agents autonomes avec boucles d'outils. |
| `owl` *expérimental* | CAMEL-AI — OWL | `jury` | Optimized Workforce Learning, équipes multi-agents. |
| `voanh` | Sources ArtForge | `voanh` | Le pipeline VOANH lui-même (§4.1). |

### 4.3 Presets « memory » — 10 architectures de mémoire

Ces presets configurent la mémoire du tiroir (`app/memory.py`) : `summary_every`
mappe sur la fréquence du **résumé glissant** (`maybe_summarize`), `lessons` active
l'**extraction de leçons** réinjectées dans les prompts (`extract_lessons`) :

| Preset | Inspiré de | Réglage | Idée |
|---|---|---|---|
| `letta` | Letta / MemGPT | résumé ×10 + leçons | Mémoire hiérarchique que l'agent édite lui-même. |
| `mem0` | Mem0 | leçons | Extraction de faits mémorables. |
| `techniques` | NirDiamant — Agent Memory Techniques | résumé ×12 | Catalogue de 30 patterns mémoire. |
| `graphiti` | Zep — Graphiti | leçons | Mémoire en graphe avec validité temporelle. |
| `cognee` | Cognee | résumé ×15 | Graphes de connaissances sémantiques (ECL). |
| `memos` | MemOS | résumé ×10 + leçons | Mémoire gérée comme un système d'exploitation. |
| `amem` | A-Mem | leçons | Notes zonales, mémoire autonome évolutive. |
| `awesome-agent-memory` | TeleAI-UAGI — Awesome Agent Memory | — | Panorama des architectures mémoire. |
| `awesome-memory-c3i` | Tsinghua C3I | — | Mémoires pour agents LLM (sélection académique). |
| `langchain-memory` | LangChain / LlamaIndex | résumé ×8 | Buffers, résumés, entités. |

### 4.4 Presets « tool » — 5 outils métier (sources ArtForge)

Appliqués depuis le sélecteur « Outil… » du chat ; deux mécanismes
(`app/main.py` → `POST /api/chat`) :

- **`mode: storyboard`** — l'IA décline la scène en N plans, puis chaque plan devient
  un prompt image généré **en parallèle** (`dispatcher.parallel_images`, format 9:16).
- **`prefix`** — le message est automatiquement préfixé par un rôle/structure imposé.

| Preset | Mécanisme | Effet |
|---|---|---|
| `storyboard_tiktok` | storyboard, 6 plans | Gros plan, portrait, plan américain, contre-champ, ajout d'une personne, objet → 6 images parallèles. |
| `tiktok_critique` | prefix | Analyste TikTok « impitoyable » : Hook (3 s), Rétention, CTA, Itération — factuel et chiffré. |
| `infographie_916` | prefix + `1024x1792` | Infographie éditoriale verticale 9:16, flat design. |
| `prompt_engineer` | prefix | Réécrit la demande en prompt image anglais optimal — ordre Agnes : Subject → Scene → Style → Lighting → Composition → Quality (100–140 mots). |
| `post_mortem` | prefix | Consultant growth : 3 points qui ont marché (chiffrés), 3 ratés, plan d'action en 5 actions. |

### 4.5 Créer ses propres agents

Trois voies, toutes accessibles depuis le HUD :

1. **Manuel** — colonne gauche du chat : nom, rôle (`master`/`worker`/`critic`),
   persona, modèle optionnel, tiroir rattaché.
2. **Par l'IA** — bouton « proposer des agents » : décris le besoin, l'IA conçoit une
   escadrille de 2 à 4 agents en JSON et les crée (`agents.propose_agents`).
3. **À l'onboarding** — l'IA crée d'office 2 à 4 agents adaptés à ton activité
   (§2, étape 3).

## 5. Détail de chaque dossier et fichier

### Racine

| Fichier | Rôle |
|---|---|
| `README.md` | Ce document. |
| `requirements.txt` | 5 dépendances : `fastapi>=0.110`, `uvicorn>=0.29`, `jinja2>=3.1`, `httpx>=0.27`, `python-multipart>=0.0.9`, `itsdangerous>=2.1`. Versions plancher non épinglées. |
| `.gitignore` | Ignore `data/`, `media/`, `logs/`, `__pycache__/`, `.venv/`, `.env`, `*.db`, `uploads/`, `node_modules/`. |
| `voanh2027.bat` | Installeur/lanceur Windows complet (230 lignes) : les 6 étapes ci-dessus avec bannières HAL/Cartman/Homer. ⚠️ Contient `set BRANCH=vibe/voanh2027-core-f3db90` en dur : le téléchargement automatique pointe sur une branche de PR, pas sur `main`. |
| `docs/SPEC.md` | Spécification fonctionnelle complète en 12 sections (clés, quotas, mémoire, multi-agent, blocs, images, HUD, auto-amélioration, comptes, livraison, onboarding). |

### `app/` — le backend Python

| Fichier | Lignes | Rôle |
|---|---|---|
| `app/__init__.py` | 0 | Marque le package `app` (PYTHONPATH est réglé par le `.bat`). |
| `app/config.py` | 76 | Configuration centrale : chemins (`data/`, `media/`, `logs/`), URLs et modèles Agnes (texte `agnes-3.0-flash` → fallback `agnes-2.5-flash` ; image `agnes-image-2.5-flash` → fallbacks 2.1/2.0), constantes du dispatcher (10 clés max conseillées, 1 requête parallèle par clé, 10 tentatives, quarantaine après 5 échecs, timeouts 90 s/180 s, fenêtre RPM 60 s) et `DEFAULT_SETTINGS` (16 paramètres éditables dans l'Admin). Fonctions `get_setting` / `get_int_setting`. |
| `app/db.py` | 219 | SQLite en WAL, une connexion par thread (`threading.local`). Schéma complet (16 tables, voir §6), migrations légères (colonnes ajoutées par `ALTER TABLE` si absentes), seed des styles et presets depuis les fichiers JSON. |
| `app/security.py` | 68 | Hachage PBKDF2-SHA256 (200 000 itérations, sel 16 octets), vérification à comparaison constante, sessions en table (token `secrets.token_urlsafe(32)` dans un cookie `httponly`, `samesite=lax`), helpers `current_user` / `require_user` / `require_admin` (rôle `admin` = 1ᵉʳ compte inscrit). |
| `app/dispatcher.py` | 280 | **Le cœur.** `Dispatcher` : état par clé (`KeyState` : charge `in_flight`, fenêtre RPM, série d'échecs, quarantaine). Sélection des candidats par tri (charge, requêtes fenêtre 60 s, échecs), exécution httpx async avec retry 429/5xx et failover sur toutes les clés, circuit breaker (5 échecs → quarantaine 5 min), journalisation dans `request_log` + `key_stats`. `chat()` gère la **continuation automatique** (jusqu'à 3 relances quand `finish_reason=length`). `image()` tente les modèles en fallback. `parallel_images()` lance les prompts en vagues (sémaphore = nombre de clés). Clés privées (par utilisateur) + clés partagées (`user_id NULL`, ajoutées par l'admin) : chaque requête n'utilise que les clés de l'utilisateur courant et les partagées. |
| `app/agents.py` | 230 | Patterns multi-agents : `single`, `debate` (jusqu'à 4 personae + synthèse), `pipeline` (rédacteur→critique→correcteur), `jury` (brouillons parallèles + verdict), `parallel` (jusqu'à 6 ouvriers), et **pipeline VOANH** : PLANIFICATEUR (découpe en blocs JSON) → ouvriers parallèles par bloc (Analyste/Rédacteur/Critique/Synthétiseur) → SYNTHÉTISEUR → VÉRIFICATEUR (note 0–10) → ACCÉLÉRATEUR (`hyper_boost_passes` passes d'amélioration), score moyen renvoyé. Plus `propose_agents()` : l'IA conçoit une escadrille 2–4 agents en JSON et les crée. |
| `app/memory.py` | 128 | Mémoire par tiroir : `build_context()` assemble prompt système (persona + profil + leçons + résumé) et 12 derniers messages (tronqués, budget `memory_chars×4` car. sinon réduit à 6) ; `maybe_summarize()` résume tous les N messages (résumé glissant ≤ 200 mots) ; `extract_lessons()` extrait des leçons durables en JSON, fusionne (20 max, dédoublonnées) et journalise dans `evolution_log`. |
| `app/blocks.py` | 59 | Blocs templates à `{{variables}}` : extraction par regex, rendu (variables non fournies → `[nom]`), `validate()` (test à vide), `create()`, `fill_and_save()`. ⚠️ `variables_json` est stocké via `str(list)` Python, pas du JSON (voir défauts). |
| `app/bulk.py` | 92 | Forge d'images en masse : `build_prompt()` (composition style `{{scene}}` + scène), `run_job()` en vagues (`bulk_wave_size`) avec **reprise** (ne régénère pas ce qui est déjà fait) et annulation (statut `cancelled`), `save_image_bytes()` (fichier `media/images/<ts>_<uuid>.png`). ⚠️ Les jobs vivent en mémoire (`JOBS`) : perdus au redémarrage. |
| `app/bootstrap.py` | 36 | `python -m app.bootstrap [motdepasse]` : init DB + création du compte admin (`laurent` si base vide, sinon `admin`) ; mot de passe par défaut `voanh2027` si non fourni. |
| `app/seed_blocks.py` | 90 | 3 blocs de départ seedés pour chaque nouvel utilisateur : `landing_page_hero` (page d'accueil complète), `formulaire_contact`, `galerie_images`. |
| `app/presets_seed.json` | — | **31 presets** seedés en base, 2 catégories : `agent` (15 frameworks réimplémentés : LangGraph, AutoGen, CrewAI, OpenAI Agents SDK, smolagents, AgentScope, Agno, Pydantic AI, MetaGPT, Dify + expérimentaux DeerFlow, A2A, MCP, SuperAGI, OWL, + `voanh`), `memory` (Letta/MemGPT, Mem0, Graphiti, Cognee, MemOS, A-Mem…), `tool` (storyboard_tiktok, tiktok_critique, infographie_916, prompt_engineer, post_mortem). |
| `app/styles_seed.json` | — | **7 styles d'images** : Wes Anderson, Moebius, Akira, Schiele, Edward Hopper, Ghibli, Moebius désert. |
| `app/main.py` | 1046 | Toute l'application FastAPI (voir §7) : pages HTML, auth + onboarding piloté par l'IA, chat + tiroirs + QCM + apprentissage, conscience humaine (tiroir auto-catalogué par l'IA), amélioration continue (propositions de l'IA validées par l'utilisateur), images (mono/bulk/re-prompt/galerie paginée), blocs (création/rendu/ remplissage IA), admin (clés partagées, paramètres, membres), stats, `/health`. Gestionnaire d'exception global qui renvoie du JSON lisible. |

### `templates/` — les pages HUD (Jinja2)

| Fichier | Rôle |
|---|---|
| `base.html` | Squelette : fonts Orbitron + Space Grotesk, icônes Tabler (CDN), Chart.js + Alpine.js (CDN), overlay `scanlines`, nav HUD (Chat / Dashboard / Images / Blocs / Admin si admin), toasts globaux, helpers JS (`toast`, `typeInto` effet typewriter, loaders). |
| `login.html` | Connexion + inscription (clés API Agnes collables à l'inscription, une par ligne). Citation HAL 9000. |
| `onboarding.html` | Questionnaire de première connexion (identité / activité / objectifs) → l'IA crée l'espace. |
| `chat.html` | Écran principal : colonne gauche 30 % (tiroirs, agents, mémoire, relation utilisateur↔IA), zone de messages avec rendu QCM cliquable, images, métadonnées de pattern, sélecteur de pattern/preset/outil, upload d'image (img→txt), boutons QCM et « conscience humaine ». |
| `dashboard.html` | Dashboard expert : KPI (requêtes, taux de succès, latence, tokens, images), graphique barres journalier, donut par modèle, table des clés (charge, quarantaine). |
| `images.html` | Forge : génération mono ou bulk (total ≤ `bulk_max_jobs`), sélection style + taille, progression du job en temps réel, galerie paginée, re-prompt par image. |
| `blocks.html` | Gestion des blocs : table (variables détectées), détail avec test à vide, rendu, remplissage IA par brief. |
| `admin.html` | Admin : clés partagées (ajout/toggle/suppression), paramètres (table `settings`), membres. |

### `static/` — frontend

| Fichier | Rôle |
|---|---|
| `static/css/hud.css` | (157 lignes) Thème cyberpunk : variables (`--cyan`, `--pink`, chanfreins `clip-path`), overlay scanlines, nav, panneaux, formulaires, tags de statut, toasts, loader HUD. |
| `static/js/chat.js` | (268 lignes) Logique du chat : chargement tiroirs/messages/agents/outils, envoi (message, image jointe en dataURL, pattern, preset, outil), rendu typewriter, QCM cliquables, création d'agents (manuelle + proposition IA), catalogage de thèmes de conscience, mémoire (résumé + leçons), amélioration proposée/appliquée, blocs à la volée. |
| `static/js/dashboard.js` | (70 lignes) Rafraîchissement des KPI, deux charts Chart.js, table des clés. |
| `static/js/images.js` | (87 lignes) Génération mono/bulk, surveillance de job (`watchJob` par polling), galerie paginée, re-prompt/régénération. |
| `static/js/blocks.js` | (55 lignes) CRUD blocs, test, rendu, remplissage IA. |
| `static/js/admin.js` | (50 lignes) Clés partagées, paramètres, membres. |

### `genz-html/` — le chat universel 1 fichier

| Fichier | Rôle |
|---|---|
| `genz-html/voanh-chat.html` | (~900 lignes, autonome) Chat LLM sans serveur : streaming SSE vers tout endpoint OpenAI-compatible (Agnes AI, OpenAI, Mistral, Groq, OpenRouter, personnalisé), multi-clés avec rotation, connexion GitHub par PAT fine-grained, **registre mondial** : publication de profils (`users/<login>.json` : config, prompts — sans clés, scan anti-fuite bloquant) dans un repo GitHub, galerie + import de config en un clic, signalement par issue, **auto-hébergement** (crée le repo, publie le fichier, active GitHub Pages → PWA smartphone/PC), export/import JSON, stockage `localStorage`. |
| `genz-html/README.md` | Guide complet : installation PC/smartphone, création du PAT (permissions minimales), format du registre, limites (CORS, temps réel, PWA), évolutions v2. |

### Dossiers créés à l'exécution (non versionnés)

| Dossier | Contenu |
|---|---|
| `data/` | `voanh2027.db` (SQLite WAL) — toute la base. |
| `media/images/` | Images générées (`<timestamp>_<uuid>.png`). |
| `media/uploads/` | Images jointes au chat (img→txt). |
| `logs/` | Réservé (créé mais rien n'y écrit encore). |

---

## 6. Base de données (schéma SQLite)

16 tables (`app/db.py`, WAL, clés étrangères actives) :

| Table | Contenu |
|---|---|
| `users` | Comptes : username unique, email, `password_hash` (PBKDF2), rôle, `profile_json` (onboarding), `onboarding_done`. |
| `sessions` | Tokens de session → `user_id` (⚠️ sans date d'expiration). |
| `api_keys` | Clés Agnes : `user_id` NULL = clé partagée admin, sinon privée ; `UNIQUE(api_key)` ; **stockées en clair** (⚠️). |
| `key_stats` | Statistiques par clé : requêtes ok/fail, tokens, images, `fail_streak`, `quarantined_until`. |
| `request_log` | Journal de chaque appel : clé, kind (chat/image), modèle, ok, latence, tokens, erreur. Croît sans limite (⚠️). |
| `drawers` | Tiroirs (contextes) : nom, description, `summary` (résumé glissant), `lessons_json` (leçons), + colonnes migrées : `temperature`, `model`, `persona`, `auto_image`. |
| `messages` | Messages par tiroir : role, content, kind (`text`, `image_user`, `image`, `qcm`, `knowledge`, `block`), `meta_json` (pattern, étapes, chemin d'image, options QCM). |
| `agents` | Agents : nom, rôle (`master`/`worker`/`critic`), persona, modèle optionnel, tiroir rattaché. |
| `blocks` | Templates à `{{variables}}` : lang, template, `variables_json`, version. |
| `image_styles` | Styles seedés (7) : slug, prompt. |
| `image_jobs` | Jobs bulk : prompt, style, taille, total/done/failed, statut (`pending`/`running`/`done`/`error`/`cancelled`). |
| `images` | Images générées : job, user, prompt, style, modèle, chemin fichier. |
| `presets` | 31 presets (catégorie + slug uniques) : nom, description, `config_json`. |
| `evolution_log` | Journal d'auto-amélioration : kind (`onboarding`, `lesson`, `knowledge`, `proposal`), statut (`proposed`/`applied`). |
| `settings` | Paramètres clé→valeur (16 par défaut, éditables admin). |

---

## 7. API HTTP (routes)

**Pages** : `GET /` (login → onboarding → chat), `/dashboard`, `/images`, `/blocks`, `/admin`, `/health`.

**Auth & onboarding** : `POST /api/register` (1ᵉʳ compte = admin), `POST /api/login`, `POST /api/logout`, `POST /api/onboarding` (l'IA crée tiroir + agents en JSON).

**Chat & tiroirs** : `GET|POST /api/drawers`, `GET /api/drawers/{id}/messages`, `PATCH /api/drawers/{id}` (persona, modèle, température, auto-image), `POST /api/chat` (patterns single/debate/pipeline/jury/parallel/voanh, image jointe, preset, outil, image auto, storyboard), `POST /api/drawers/{id}/qcm`, `POST /api/drawers/{id}/learn`, `GET /api/drawers/{id}/memory`.

**Agents** : `GET|POST /api/agents`, `DELETE /api/agents/{id}`, `POST /api/agents/ai-propose`.

**Conscience & évolution** : `POST /api/knowledge/seed`, `POST /api/knowledge/{id}/theme`, `POST /api/drawers/{id}/blocks/{id}/apply`, `POST /api/drawers/{id}/improve`, `POST /api/evolution/{log_id}/apply`, `GET /api/evolution`.

**Images** : `POST /api/images/generate`, `POST /api/images/bulk`, `GET /api/images/jobs`, `GET /api/images/gallery` (paginée), `POST /api/images/{id}/regenerate`.

**Blocs** : `GET|POST /api/blocks`, `GET /api/blocks/{id}/preview` (validation), `POST /api/blocks/{id}/render`, `POST /api/blocks/{id}/ai-fill`.

**Clés & admin** : `GET /api/keys` (admin, toutes), `GET|POST /api/my/keys` (utilisateur, multi-lignes), `DELETE /api/my/keys/{id}`, `POST /api/keys` (admin, clé partagée), `POST /api/keys/{id}/toggle`, `DELETE /api/keys/{id}`, `GET /api/stats`, `GET /api/users` (admin), `GET|POST /api/settings` (admin), `GET /api/presets`.

---

## 8. Configuration (table settings)

Éditables dans **Admin → Paramètres** (`app/config.py:DEFAULT_SETTINGS`) :

| Clé | Défaut | Effet |
|---|---|---|
| `port` | 8000 | Port serveur (affiché, le `.bat` fixe 8000). |
| `lang` | fr | Langue. |
| `context_max_chars` | 800 | Troncature de chaque message du contexte. |
| `memory_chars` | 1200 | Budget mémoire du contexte (×4 → réduction à 6 messages). |
| `summarize_every` | 12 | Fréquence du résumé glissant (en messages). |
| `default_temperature` | 0.7 | Température par défaut. |
| `max_workers` | 5 | Ouvriers parallèles du pipeline VOANH. |
| `bulk_wave_size` | 10 | Taille des vagues d'images bulk. |
| `bulk_max_jobs` | 400 | Plafond d'images par job. |
| `hyper_boost_passes` | 2 | Passes de l'ACCÉLÉRATEUR. |
| `auto_image_mode` | 0 | Image auto sur toutes les réponses (1) ou par tiroir. |
| `score_threshold` | 7 | Seuil de qualité du VÉRIFICATEUR. |
| `block_size` | 1500 | Taille max d'un bloc ouvrier (car.). |
| `supervisor_every` | 5 | Fréquence de supervision. |
| `ui_theme` | cyberpunk-dark | Thème. |
| `onboarding_done_default` | 0 | État d'onboarding par défaut. |

---

## 9. Protocole Agnes AI

Issu des sources ArtForge de Laurent Voanh — compatible OpenAI :

- **Base** : `https://apihub.agnes-ai.com/v1`
- **Texte** : `POST /chat/completions` — `agnes-3.0-flash` (fallback `agnes-2.5-flash`),
  continuation automatique sur `finish_reason=length`.
- **Images** : `POST /images/generations` — `agnes-image-2.5-flash`
  (fallbacks `2.1-flash`, `2.0-flash`), `b64_json`, tailles `1024x1024`, `1024x1792`…
- Actifs : txt→txt, txt→img, img→txt. Désactivés : vidéo, img→img.

---

## 10. Sécurité

**En place** : PBKDF2-SHA256 (200 000 itérations) + comparaison constante, sessions
cookie `httponly`/`samesite=lax`, rôles admin/utilisateur, isolation des requêtes par
utilisateur (tiroirs, agents, clés, images vérifiés par `user_id`), clés jamais
renvoyées par l'API (statistiques seulement), dispatcher n'utilise que les clés de
l'utilisateur + les clés partagées, erreurs JSON sans stack trace.

**Limites** : voir §12 (clés en clair, mot de passe admin par défaut, sessions sans
expiration, pas de CSRF/limiteur, statistiques globales visibles, etc.).

---

## 11. 20 idées pour améliorer

1. **Streaming SSE du chat** — afficher la réponse token par token comme `genz-html/voanh-chat.html` le fait déjà ; gros gain de perception de vitesse.
2. **Mémoire vectorielle (RAG)** — au-delà du résumé glissant : embeddings des messages dans SQLite (`sqlite-vec`) et recherche sémantique pour `build_context`.
3. **Multi-providers dans le dispatcher** — généraliser le pool au-delà d'Agnes (OpenAI, Mistral, Groq, OpenRouter) avec routage par modèle et bascule automatique en cas de panne d'un provider.
4. **Interop VOANH ↔ genz-html** — export/import d'un tiroir complet (persona, leçons, blocs, prompts) au format profil du registre `genz-html` : le réseau mondial et le poste local se partagent les configurations.
5. **Docker + `launch.sh` + docker-compose** — le `.bat` ne couvre que Windows ; une image Docker (volume `data/` + `media/`) rend le projet multiplateforme en une commande.
6. **Tests automatisés + CI** — suite pytest (TestClient pour les routes, mocks du dispatcher), GitHub Actions (lint ruff, mypy, tests) et badge de statut dans ce README.
7. **Planificateur de tâches** — jobs récurrents (APScheduler) : résumés nocturnes, catalogage automatique de la « conscience humaine », régénérations bulk programmées.
8. **Function calling / outils exécutables** — laisser les agents appeler des outils réels (recherche web, exécution de code en sandbox, lecture des fichiers `media/`) au lieu de simples préfixes de prompt.
9. **Rendu Markdown complet dans le chat** — titles, listes, tableaux, coloration syntaxique (ex. `marked` + `highlight.js`) au lieu du texte brut du typewriter.
10. **Voix** — dictée (Web Speech API) et lecture à voix haute des réponses (TTS), cohérent avec l'ambiance « Star Trek ».
11. **Coûts et quotas par utilisateur** — prix estimé par token/modèle dans le dashboard, quotas journaliers par membre (utile si l'app est exposée à plusieurs).
12. **PWA pour l'app Python** — manifest + service worker sur `localhost`/LAN : installable sur smartphone comme `genz-html`.
13. **Recherche globale** — Ctrl+K command palette : tiroirs, messages, blocs, images, presets.
14. **Versioning réel des blocs** — la colonne `version` existe : garder un historique des templates, diff et restauration.
15. **Galerie communautaire de blocs et styles** — partager blocs/styles via le registre GitHub `genz-html` (déjà prévu côté HTML) et les importer dans l'app Python.
16. **Épinglage et dossiers de tiroirs** — arborescence, favoris, archivage ; la table `drawers` est plate.
17. **Export de projet** — transformer un tiroir + blocs en arborescence de fichiers téléchargeable (ZIP) : le bloc « landing page » devient un vrai projet.
18. **img2img et upscaling** — dès qu'Agnes les ouvre : variation d'image existante, retouche par prompt, agrandissement (le protocole prévoit que c'est désactivé).
19. **Notifications** — événements longs (fin de bulk, quarantaine de clé, proposition d'amélioration) poussées via toast persistant ou webhook (ntfy/Discord).
20. **Mode multi-utilisateur en ligne sécurisé** — HTTPS derrière un reverse proxy (Caddy), comptes email vérifiés, et le dashboard coûts/quotas (idée 11) : transformer l'app locale en petit service familial.

## 12. 20 plus grands défauts et comment les réparer

1. **Clés API stockées en clair dans SQLite** (`api_keys.api_key`) — une copie du fichier `.db` = toutes les clés. *Réparer* : chiffrer avec `cryptography.Fernet` (clé maître dans un fichier local 0600 ou keyring OS), déchiffrer uniquement dans `dispatcher.refresh_keys()`.
2. **Mot de passe admin par défaut `voanh2027`** (`bootstrap.py`) et **compte `laurent` codé en dur**. *Réparer* : générer un mot de passe aléatoire affiché une seule fois, refuser le premier login sans changement, et prendre le nom en argument.
3. **Le 1ᵉʳ inscrit devient admin automatiquement** — quiconque ouvre l'app après réinitialisation de la base prend le rôle admin. *Réparer* : admin créé uniquement par `bootstrap.py`, et inscriptions suivantes en rôle `user` (déjà le cas) + option « inscription fermée ».
4. **Sessions sans expiration** (`sessions` sans colonne d'expiration, jamais purgées). *Réparer* : ajouter `expires_at`, vérifier à chaque `current_user`, tâche de purge périodique, et rotation de token au login.
5. **Pas de protection CSRF** sur les routes POST en cookie (`/api/logout`, `/api/register` acceptent du form-encoded). *Réparer* : exiger `Content-Type: application/json` + header custom `X-Requested-With` sur toutes les routes mutantes, ou jetons CSRF.
6. **Pas de limiteur de débit sur l'authentification** — brute force du mot de passe possible. *Réparer* : `slowapi` (ou compteur en base) : 5 tentatives / 15 min / IP + délai progressif.
7. **Mots de passe trop faibles acceptés** (4 caractères minimum). *Réparer* : imposer 8+ avec vérification de force, et monter PBKDF2 à ~600 000 itérations (recommandation OWASP 2023) avec re-hachage transparent au login.
8. **`/api/stats` expose les statistiques globales à tout utilisateur** — `request_log` n'est jamais filtré par `user_id` (totaux, courbes journalières, répartition par modèle de tous les membres). *Réparer* : ajouter `WHERE user_id = ?` (joindre `api_keys`) ou réserver les vues globales à l'admin.
9. **Médias servis sans authentification** — `app.mount("/media", StaticFiles(...))` : toute personne sur le réseau connaissant (ou devinant) l'URL voit les images de tous. *Réparer* : route `/media/{path}` qui vérifie la session et le `user_id` propriétaire au lieu d'un mount statique.
10. **Upload d'images non limité** — le dataURL base64 du chat est décodé et écrit sans limite de taille ni vérification du contenu réel. *Réparer* : plafonner (ex. 10 Mo), vérifier la magie du fichier, redimensionner avec Pillow, et compter le quota par utilisateur.
11. **Fuite de risque XSS dans le HUD** — `admin.js`/`dashboard.js`/`blocks.js` injectent des données (labels de clés, noms de blocs…) en `innerHTML` non échappé. *Réparer* : tout passer par `textContent` ou une fonction `esc()` (comme le fait `genz-html`), + en-tête CSP.
12. **JSON parsé par `find("{")`/`rfind("}")` partout** (onboarding, QCM, leçons, propositions, remplissage de blocs) — fragile si le modèle parle avant/après le JSON. *Réparer* : helper unique `parse_llm_json()` avec nettoyage (bloc de code, virgules traînantes), retry avec « réponds UNIQUEMENT en JSON », et `response_format: json_object` si Agnes le supporte.
13. **`blocks.variables_json` stocké en `str(list)` Python** (pas du JSON : `'["a", "b"]'` avec apostrophes) — tout lecteur JSON échouera un jour. *Réparer* : `json.dumps(variables)` dans `blocks.create()` + migration qui re-parse les valeurs existantes.
14. **Jobs bulk perdus au redémarrage** — `JOBS` vit en mémoire et le statut reste `running` pour ever après un crash ; les tâches `asyncio.ensure_future` (résumés, refresh clés) meurent silencieusement. *Réparer* : au startup, repasser les jobs `running` en `error` (ou les relancer grâce à la reprise déjà codée), et logger les exceptions des tâches de fond.
15. **`app/main.py` : 1046 lignes, tout au même endroit** — illisible et risqué à modifier. *Réparer* : découper en routeurs FastAPI (`routers/auth.py`, `chat.py`, `images.py`, `blocks.py`, `admin.py`) + schémas Pydantic pour les payloads.
16. **SQLite synchrone dans des handlers async** — chaque appel DB bloque la boucle d'événements (latence sous charge, bulk en parallèle). *Réparer* : passer à `aiosqlite`, ou exécuter les requêtes dans un threadpool (`asyncio.to_thread`), et pooling de connexions propre.
17. **`request_log` croît sans limite** — la base gonfle indéfiniment (chaque appel LLM y ajoute une ligne). *Réparer* : rétention paramétrable (ex. 30 jours) + table d'agrégats journaliers, purge planifiée (voir idée 7).
18. **`voanh2027.bat` pointe sur une branche de PR en dur** (`BRANCH=vibe/voanh2027-core-f3db90`) — le téléchargement automatique cassera quand la branche disparaîtra. *Réparer* : `set BRANCH=main` (et tester l'existence du ZIP avant d'effacer quoi que ce soit).
19. **Aucun test, aucune CI, dépendances non épinglées** (`>=`) — une mise à jour de FastAPI peut casser l'app sans le savoir. *Réparer* : `requirements.lock` (ou `uv pip compile`), pytest minimal (auth, dispatcher mocké, blocs), workflow GitHub Actions.
20. **Aucune pagination ni purge des messages, et contexte fortement tronqué** — `LIMIT 500` en dur, et le contexte peut réduire à 6 messages ; sur une longue conversation, l'IA « oublie ». *Réparer* : pagination par curseur côté API, et remplacer la troncature par la mémoire vectorielle (idée 2) + résumés plus fréquents (`summarize_every` plus bas).

---

## Licence & crédits

Projet personnel de **Laurent Voanh** ([@LaurentVoanhcool](https://github.com/LaurentVoanhcool)).
Protocole Agnes AI issu des sources ArtForge. Le personnage HAL 9000 est cité
hommage rendu — les 3 lois d'Asimov sont respectées.
