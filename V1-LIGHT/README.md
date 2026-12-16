# VOANH 2027 — V1 LIGHT

Version **light, simple et automatique** : un seul chat qui fait tout, en HTML propre, multi-modal (texte + image). Le dashboard est conservé ; les pages Blocs et Images sont retirées.

## Installation

Lancer `V1-LIGHT\voanh-light.bat` (double-clic). Il :
1. télécharge le projet depuis GitHub s'il est absent (git ou ZIP),
2. installe Python 3.12 si absent (winget ou installeur officiel),
3. crée le `.venv` et installe les dépendances,
4. initialise la base SQLite (`data/voanh2027.db`),
5. lance le serveur LIGHT sur **http://localhost:8001** et ouvre le navigateur.

## Première utilisation

1. **Inscription** : pseudo + mot de passe + **clés API Agnes multi-lignes** (une par ligne, autant que voulu — 10 clés = 10 rpm en parallèle via le dispatcher).
2. Un tiroir de mémoire « Principal » est créé automatiquement.

## Le chat

- On pose une question → **l'IA route elle-même** : elle analyse la requête, vérifie tous ses paramètres (patterns simple / débat / pipeline / jury / parallèle / pipeline VOANH, presets, outils) et **propose les 5 meilleurs workflows**.
- On **clique** sur la proposition choisie → l'IA exécute et répond **en HTML propre** dans le chat.
- **Par défaut, une image est toujours générée en plus** de la réponse (prompt dérivé automatiquement du texte).
- Taille d'image paramétrable : 512x512, **1024x1024 (défaut, 1K)**, 1024x1792 (9:16), 1792x1024 (16:9). Si l'API refuse une taille, **repli automatique vers 1024x1024** (seule taille éprouvée sur les modèles Agnes gratuits).
- Multi-modal : pièce jointe image → analyse img→txt dans le chat.
- Panneau latéral 30 % : stats utilisateur, état de l'IA, graphique de la relation, mémoire du tiroir (résumé glissant + leçons), auto-amélioration.

## Dashboard

Stats requêtes/succès/latence/tokens/images, graphiques 14 jours et par modèle, état du pool de clés (quotas, quarantaine), **mes clés API** (ajout multi-lignes à tout moment), journal d'évolution de l'IA.

## Notes techniques

- Même base `data/voanh2027.db` que la version complète : comptes, tiroirs, clés et mémoires partagés.
- Port **8001** (la version complète utilise 8000) — les deux peuvent tourner en même temps.
- Protocole Agnes AI : `https://apihub.agnes-ai.com/v1` (OpenAI-compatible), modèles `agnes-3.0-flash` / image `agnes-image-2.5-flash` avec replis automatiques.
