# VOANH 2027 — Plateforme LLM multi-agent, multi-modal, multi-clé

Application locale (PC) 100 % Python : chat LLM futuriste type HUD sci-fi, 10 clés API
Agnes AI en parallèle, mémoire par tiroir auto-apprenante, agents maître/sous-agents,
génération d'images en bulk avec styles, blocs templates à variables, dashboards expert.

## Spec complète

Voir [docs/SPEC.md](docs/SPEC.md).

## Installation (Windows)

Lancer `voanh2027.bat` : il installe Python si absent, crée le venv, installe les
dépendances, initialise la base SQLite, crée le compte admin, lance le serveur et
ouvre le navigateur.

## Protocole Agnes AI (issu des sources ArtForge)

- Base : `https://apihub.agnes-ai.com/v1` (compatible OpenAI)
- Texte : `POST /chat/completions` — `agnes-3.0-flash` (fallback `agnes-2.5-flash`)
- Images : `POST /images/generations` — `agnes-image-2.5-flash` (`b64_json`, 1024x1024)
