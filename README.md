# VOANH 2027 — Plateforme LLM multi-agent, multi-modal, multi-clé

Application locale (PC) 100 % Python : chat LLM futuriste type HUD sci-fi, 10 clés API
Agnes AI en parallèle, mémoire par tiroir auto-apprenante, agents maître/sous-agents,
génération d'images en bulk avec styles, blocs templates à variables, dashboards expert.

## Spec complète

Voir [docs/SPEC.md](docs/SPEC.md).

## SOCIO — Centre de recherche multi-agents

Monté sur `/socio/` : on écrit un sujet précis (climat, justice environnementale,
actions urgentes) et le centre produit **200 textes en bulk** via un workflow
multi-agents (Bureau → Programme → Production → Cohérence), chaque clé API
respectant **son RPM individuel**. Vue live en AJAX/SSE : agents, textes, images,
variables créées par l'IA, reprogrammation à chaud.
Voir [SOCIO/README.md](SOCIO/README.md).

## Installation (Windows)

Lancer `voanh2027.bat` : il installe Python si absent, crée le venv, installe les
dépendances, initialise la base SQLite, crée le compte admin, lance le serveur et
ouvre le navigateur.

## Protocole Agnes AI (issu des sources ArtForge)

- Base : `https://apihub.agnes-ai.com/v1` (compatible OpenAI)
- Texte : `POST /chat/completions` — `agnes-3.0-flash` (fallback `agnes-2.5-flash`)
- Images : `POST /images/generations` — `agnes-image-2.5-flash` (`b64_json`, 1024x1024)
