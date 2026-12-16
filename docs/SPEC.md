# VOANH 2027 — Spécification complète

## 1. Vue d'ensemble
Application locale 100 % Python (FastAPI + SQLite), interface web HUD science-fiction.
Flat design, SVG légers, icônes via CDN libres (Iconify/Tabler/Lucide), style cyberpunk
(HUD sombre, chanfreins, lueurs, accents cyan/teal).

## 2. Gestion des 10 clés API — Dispatch Master
- Pool de 10 clés Agnes AI exécutées en parallèle (asyncio) → ~10 RPM cumulés.
- Sélection intelligente : modèle dispo, quota restant, charge, échecs récents.
- Circuit breaker : clé en échec répété → quarantaine jusqu'à reset de fenêtre.
- Rotation + failover + retry sur 429/5xx. Modèles : `agnes-3.0-flash` (fallback
  `agnes-2.5-flash`), `agnes-image-2.5-flash` (fallbacks 2.1/2.0).
- Limites : txt→txt, txt→img, img→txt actifs ; vidéo et img→img désactivés.
- Création d'agents maître / sous-agents par l'utilisateur + propositions par l'IA.
- Presets agentiques (workflows réimplémentés) : LangGraph, AutoGen, CrewAI,
  OpenAI Agents SDK, smolagents, AgentScope, Agno, Pydantic AI, MetaGPT, Dify
  + expérimentaux : DeerFlow, A2A, MCP, SuperAGI, OWL.

## 3. Quotas & tableaux de bord
Dashboard expert (Chart.js) : RPM, tokens, requêtes, jauges de quota, historique,
latence, taux de succès, images générées, vue temps réel du bulk. Tout est
paramétrable dans l'Admin (table settings).

## 4. Mémoire par tiroir — moteur d'amélioration
- Tiroirs = contextes thématiques ; résumé glissant (jamais tout l'historique).
- Paramétrable : taille de contexte, fréquence de résumé, modèle de résumé.
- Auto-apprentissage : extraction de leçons après chaque session, réinjection dans
  les prompts ; l'IA note ses réponses, les patterns gagnants deviennent des réflexes.
- Presets mémoire : Letta/MemGPT, Mem0, Agent_Memory_Techniques, Graphiti, Cognee,
  MemOS, A-Mem, Awesome-Agent-Memory, Awesome-Memory-for-Agents, LangChain Memory.

## 5. Multi-agent
Patterns : débat, pipeline (rédacteur→critique→correcteur), jury/vote,
dispatcher+workers, brainstorm parallèle, pipeline VOANH issu des sources PHP
(PLANIFICATEUR → SUPERVISEUR → DISPATCHEUR → ouvriers parallèles → SYNTHÉTISEUR →
VÉRIFICATEUR → ACCÉLÉRATEUR, passes hyper_boost).

## 6. Blocs réutilisables
Blocs HTML/CSS/PHP/Python à `{{variables}}`, aperçu, tests, versioning, duplication.

## 7. Images : bulk + styles
Génération en masse (400+) par vagues parallèles sur les 10 clés, progression,
reprise, cache local `media/`, pagination systématique. Styles : Wes Anderson,
Moebius, Akira, Schiele (non nu), paramétrables. Re-questionnable : chaque image
garde son prompt, éditable et régénérable. Mode auto-contextuel.

## 8. Chat HUD « Star Trek »
Fond gris sombre, texte blanc, chanfreins, lignes de scan, lueurs, typewriting,
loaders, repositionnement auto du scroll. Colonne 30 % : profil utilisateur, état IA,
relation utilisateur↔IA (textes + graphiques), blocs à la volée. Réponses texte,
listes, QCM, images — à la demande ou auto, y compris en bulk.

## 9. Auto-amélioration
Base de « conscience humaine » construite 100 % par l'IA (cataloguée dans ses
tiroirs) et affinable par l'utilisateur. Journal d'évolution consultable.

## 10. Comptes
Inscription ultra rapide (pseudo ou email+mot de passe), sessions cookie, rôles
admin/utilisateur, tiroirs/stats/clés par membre.

## 11. Livraison
`voanh2027.bat` installe tout (Python si absent, venv, dépendances, SQLite, admin,
serveur, navigateur) avec bannières ASCII cyberpunk comiques « Laurent Voanh ».

## 12. Onboarding
Première connexion : page de configuration (qui êtes-vous, que faites-vous, que
voulez-vous) → l'IA génère automatiquement un espace dédié : tiroirs, agents,
widgets de stats personnalisés.
