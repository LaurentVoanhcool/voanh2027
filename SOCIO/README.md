# SOCIO — Centre de recherche multi-agents

**Pas un chat.** On écrit un sujet précis → le centre produit automatiquement
**200 textes en bulk** (réglable 20–400) de sociologie appliquée au changement
climatique, à la justice environnementale et aux actions urgentes — en
synchronisant le pool de clés Agnes AI, **chaque clé respectant son RPM
individuel**.

Accès : lancez VOANH 2027 puis ouvrez `/socio/` (ou le lien **SOCIO** de la nav).

## Installation (Windows)

Double-cliquez **`SOCIO/socio.bat`** : il rapatrie le projet complet si absent,
installe Python si nécessaire (winget ou installeur officiel), crée le venv,
installe les dépendances, initialise la base SQLite + le compte admin, lance le
serveur (port **8002**) et ouvre le navigateur directement sur
`http://localhost:8002/socio/`.

Après le premier lancement : collez vos clés Agnes AI dans
**Dashboard → Mes clés API** (ou à l'inscription), réglez le RPM de chaque clé
dans le panneau de gauche du centre, puis écrivez un sujet précis et lancez la
mission.

## Le workflow (issues des patterns du repo)

| Phase | Ce qui se passe |
|---|---|
| **BUREAU** | Le DIRECTEUR DE RECHERCHE rédige le programme, 3 experts débattent (sociologue des catastrophes, juriste de la justice environnementale, économiste de la transition), puis le **META-PROGRAMMEUR crée ses propres variables** (axes, angles, tons, publics, figures d'ouverture, mots-ancre, interdits) : l'IA se programme par le haut. |
| **PROGRAMME** | Le PLANIFICATEUR briefe chaque axe ; une matrice combinatoire unique (axe × angle × persona × ton × public × figure) génère 200 affectations de textes toutes différentes. |
| **PRODUCTION** | Un ouvrier-sociologue par clé API, en parallèle. Pipeline par texte : **RÉDACTEUR → VÉRIFICATEUR** (score 0–10 + détection de style IA mécanique) **→ RÉPARATEUR** si score < 8. Les 10 axes reçoivent une image d'illustration en direct. |
| **COHÉRENCE** | Le VÉRIFICATEUR GLOBAL lit le corpus par lots de 20 (doublons, hors-sujet, incohérences), l'ÉDITEUR répare les cas graves → rapport final. |

## Contre les défauts classiques de l'IA

- Chaque texte a une **ouverture imposée** (scène datée, chiffre choc, citation…)
  et un **registre** différents → jamais deux textes mécaniques.
- Les prompts **interdisent explicitement** les formules toutes faites.
- Le VÉRIFICATEUR note `MECA: oui/non` ; un style mécanique déclenche le RÉPARATEUR.
- Les 40 derniers titres sont injectés aux ouvriers → pas de répétitions.
- Le corpus entier repasse par le VÉRIFICATEUR GLOBAL en fin de mission.

## Reprogrammation à chaud

L'IA n'est jamais figée : pendant la production, tapez une **directive** dans le
panneau « Reprogrammation à chaud » (ex : *« ajoute des données chiffrées sur les
hôpitaux saturés »*). Le bureau la diffuse et **tous les ouvriers l'appliquent dès
le texte suivant**.

## Vue utilisateur (ludique, temps réel)

En AJAX/SSE (`/socio/api/missions/{id}/stream`) :
- la **chaîne de production** (5 phases) qui s'allume ;
- le **roster des agents** avec leur état live (travaille / terminé) ;
- les **textes qui pleuvent** un par un, avec titre, score, axe, persona ;
- les **variables créées par l'IA** qui apparaissent en chips ;
- les **jauges RPM de chaque clé** (fenêtre glissante 60 s) ;
- les **images d'axes** qui s'affichent à mesure ;
- l'export du **corpus complet en Markdown** à la fin.

## RPM individuel par clé

Chaque clé possède son propre RPM (table `socio_keys`, réglable en direct dans
l'UI, défaut 12). Le gouverneur (`SOCIO/keys.py`) tient une fenêtre glissante de
60 s par clé : il **bloque l'appel suivant** tant que la fenêtre de la clé n'a
pas de libre — même si toutes les autres tournent à fond. Un 429 re-charge la
fenêtre (pénalité) au lieu de griller la clé. Les appels sont épinglés à une clé
via `dispatcher.chat_on_key` / `dispatcher.image_on_key` : stats, quarantaine et
continuation automatique du dispatcher restent actives.

## Fichiers

- `socio.bat` — installeur complet Windows (Python, venv, dépendances, base,
  admin, serveur port 8002, navigateur sur `/socio/`).
- `requirements.txt` — dépendances du centre (identiques au projet racine).
- `engine.py` — mission runner : phases, agents, pipeline par texte, cohérence.
- `keys.py` — gouverneur RPM individuel par clé.
- `routes.py` — sous-app FastAPI montée sur `/socio` (page, API JSON, SSE).
- `templates/center.html`, `static/socio.css`, `static/socio.js` — console live.
