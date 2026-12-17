# SOCIOV1 V2 — Résumé du projet et options complètes

Document de cadrage avant implémentation. V1 = SOCIOV1 actuel (+ PR #9).

---

## PARTIE 1 — OÙ ON EN EST (V1 récapitulée)

### Ce qui existe et marche

| Bloc | État |
|---|---|
| App autonome `SOCIOV1/` (FastAPI + SQLite, `.bat` auto-installant) | ✅ sur `main` |
| Pool de 10 clés Agnes AI, RPM individuel strict, circuit breaker | ✅ sur `main` |
| Pipeline VOANH : PLANIFICATEUR → SUPERVISEUR → 10 ouvriers → VÉRIFICATEUR → ACCÉLÉRATEUR → SYNTHÉTISEUR | ✅ sur `main` |
| HUD temps réel AJAX (jauge, RPM, agents, typewriting, modale) | ✅ sur `main` |
| Exports Markdown/HTML + recherche plein-texte | ✅ sur `main` |
| Anti-redondance (registre de formules), grille /10, rigueur factuelle, style presse | ⏳ PR #9 (ouverte, à fusionner) |

### Budget d'appels actuel
~2,2 appels/texte (rédaction + vérification + éventuelle réécriture).
200 textes ≈ 450 appels ≈ 20-30 min sur 10 clés à 10 RPM.

### Défauts structurels restants (diagnostic externe, points A-W)
Le plus grave : **les 200 textes sont indépendants** — pas de carte de progression
narrative, les ouvriers ne voient que le titre n-1, le planificateur ne partitionne
pas l'espace argumentatif entre ses lots, pas d'audit global, pas de sources,
pas de few-shot, pas de typographie française, variables réécrites en cours de
campagne (risque d'incohérence).

---

## PARTIE 2 — CE QUE LA V2 DOIT ÊTRE (ta demande)

1. **Un seul texte final parfait**, pas 200 pavés : le livrable est une **revue
   de chercheurs** — les agents écrivent leur propre magazine (numéro de revue :
   édito, dossier, articles signés, rubriques, conclusion opérationnelle).
2. **Fusion de tous les systèmes agentiques** du repo (presets LangGraph,
   AutoGen, CrewAI, MetaGPT, DeerFlow, A2A, MCP, SuperAGI, OWL, smolagents,
   AgentScope, Agno, Pydantic AI, OpenAI Agents SDK, Dify) **et** des mécanismes
   externes listés (STORM, GPT Researcher, MetaGPT shared message pool,
   LongWriter/AgentWrite, WriteHERE, FActScore, G-Eval, Reflexion, Constitutional
   AI, BERTopic, MinHash/embeddings).
3. **40 domaines couverts**, plus seulement la sociologie : influenceur, militant
   politique, association humaniste, mouvement pacifiste, développeur/vibe
   coding, cyberpunk, journaliste, spécialiste TikTok, etc.
4. **L'IA recrute elle-même les meilleurs experts** en fonction de la question
   posée (profils dynamiques, plus d'équipe fixe).

---

## PARTIE 3 — ARCHITECTURE V2 PROPOSÉE (option recommandée : « Revue »)

### Flux complet

```
0. RECRUTEUR (1-2 appels)
   Reçoit la question → choisit 10 experts PARMI 40 profils de domaines
   (fiche : domaine, discipline,Angle unique qu'il apporte, style).
   Justifie chaque choix. Produit la composition du comité de rédaction.

1. PLANIFICATEUR / CARTOGRAPHE (2 + 8 appels)
   a. Variables auto-écrites (comme V1)
   b. Sommaire en 8 lots AVEC CONTEXTE ROULANT : chaque lot reçoit la liste
      des titres/angles des lots précédents (anti-doublon inter-lots)
   c. Chaque texte reçoit une CARTE D'ANGLE UNIQUE :
      {sous-question, référence théorique, exemple, type de section}
   d. CARTE DE PROGRESSION NARRATIVE : Qn répond à Qn-1 et prépare Qn+1
      (mécanisme AgentWrite/LongWriter)

2. SUPERVISEUR / RÉDACTEUR EN CHEF (1 appel)
   Produit 4 artefacts (0 appel supplémentaire) :
   - BIBLE DE STYLE (registre, longueur, interdits, typographie française)
   - ALLOCATION DES ANGLES par expert
   - LISTE NOIRE initiale de formulations
   - CONTRAT DE SÉRIE (structure récurrente, contenu jamais répété)

3. PRODUCTION (10 experts en parallèle, 2-3 appels/texte)
   Chaque prompt ouvrier reçoit (tout à 0 appel supplémentaire) :
   - son angle unique + carte de progression (Qn-1 → Qn → Qn+1)
   - le RÉSUMÉ ROULANT (3-5 lignes) du texte précédent
   - le FIL NARRATIF CUMULÉ (où en est l'argument)
   - le REGISTRE À 5 FAMILLES (arguments, exemples, statistiques,
     références, métaphores) avec redundancy budget (une formule ≤ N fois)
   - la LISTE NOIRE à jour
   - FEW-SHOT bon/mauvais (2 exemples du style attendu / à éviter)
   - GARDE-FOUS : max 1 injonction/paragraphe, max 2 questions rhétoriques,
     max 2 théoriciens expliqués, chiffre non sourcé interdit
   Chaque texte produit : contenu + champ SOURCES + claims atomiques listés.

4. VÉRIFICATEUR / COMITÉ DE LECTURE (1 appel/texte, appel enrichi)
   Grille G-Eval à 5 critères notés séparément + justification :
   ancrage factuel / non-redondance vs registre / conformité bible de style /
   orthographe-typographie française / progression argumentative.
   Sortie JSON structurée. Refus → raison injectée dans la réécriture
   (Reflexion). Fallback : score < seuil → flag REVUE HUMAINE (pas rejeté).

5. FACT-CHECK (1 appel par lot de 20 textes, option activable)
   Extraction des claims atomiques → vérification croisée → contradictions
   inter-textes détectées (FActScore-like en batch).

6. ACCÉLÉRATEUR (1 appel / 50 textes, rôle réduit)
   NE RÉÉCRIT PLUS LA THÈSE (variables gelées, versionnées). Il ne peut que :
   mettre à jour le registre, resserrer la liste noire, réallouer les angles
   restants. Journal de versions consultable.

7. AUDIT GLOBAL (1 appel + calculs locaux à 0 appel)
   - MinHash/SimHash local (pur Python, sans dépendance) : dedup post-hoc,
     score de similarité par paire de textes, redondance mesurée
   - 1 appel LLM : contradictions, couverture de l'espace argumentatif
     (coverage map : arguments couverts / manquants), verdict final

8. ASSEMBLAGE DE LA REVUE (2-3 appels)
   L'ÉDITEUR EN CHEF transforme les textes validés en NUMÉRO DE REVUE :
   - édito signé, sommaire thématique
   - les articles assemblés en dossier progressif (plus en vrac)
   - rubriques (chroniques, entretiens simulés, tribunes)
   - conclusion opérationnelle (5 actions urgentes max)
   - page crédits (qui a écrit quoi, scores, sources)
   Sortie : page `/revue/<id>` lisible en ligne + export HTML paginé type
   magazine + export Markdown.
```

### Budget d'appels V2 (200 textes)

| Phase | Appels |
|---|---|
| Recruteur | 2 |
| Planification | 10 |
| Superviseur | 1 |
| Production + vérification + réécritures | ~500 |
| Fact-check (batchs de 20) | 10 |
| Accélérateur | 3 |
| Audit global | 1 |
| Assemblage revue | 3 |
| **Total** | **~530** (vs ~450 en V1, +18 %) |

Durée estimée : 25-35 min sur 10 clés à 10 RPM.

### Les 40 domaines (profils d'experts disponibles au recrutement)

Sociologie, science politique, droit de l'environnement, économie de l'attention,
anthropologie du numérique, journalisme d'investigation, spécialiste TikTok/
plateformes, influenceur/créateur, militantisme climatique, mouvement pacifiste,
association humaniste/ONG, développement logiciel & vibe coding, cybersécurité,
culture cyberpunk, design urbain, agronomie, santé publique, psychologie du
travail, education/pédagogie, philosophie éthique, histoire des mouvements
sociaux, démographie, géographie critique, hydrologie, énergie, transport,
habitat/logement, alimentation/agriculture, mode/consommation, art/culture,
musique, sport, religion/laïcité, migration/exil, genre/féminisme, handicap,
vieillesse, enfance/jeunesse, rural/urbain, industrie/relocalisation.
(Le recruteur peut aussi INVENTER un profil hors liste si la question l'exige.)

### Multi-moteurs : comment les presets du repo entrent en jeu

Les systèmes agentiques listés deviennent des **profils d'orchestration**
sélectionnables par campagne (page nouvelle campagne + API) :

| Preset | Utilisé pour | Mécanisme réimplémenté |
|---|---|---|
| MetaGPT | production | shared message pool = registre 5 familles, publish-review |
| CrewAI | rédaction | rôles chercheur/rédacteur/éditeur séparés |
| LangGraph | orchestration | state machine du pipeline, état partagé persistant |
| STORM | planification | questions multi-perspectives avant sommaire |
| AutoGen | débat préalable (option) | 3 experts débattent du cadrage avant le sommaire |
| Reflexion/Self-Refine | réécriture | raison du refus injectée |
| FActScore/SAFE | fact-check | claims atomiques en batch |
| G-Eval | vérification | grille par critère + justification |
| LongWriter/AgentWrite | progression | carte narrative Qn-1→Qn→Qn+1 |
| WriteHERE | planification dynamique | suivi des besoins d'information |
| BERTopic/MinHash | audit | couverture + dedup (MinHash local, 0 dépendance) |
| Constitutional AI | style | bible de style = constitution, règles explicites |

### UI V2

- Page nouvelle campagne : champ question + choix du profil d'orchestration
  + cases à cocher (fact-check batch, débat préalable, audit final)
- HUD : cartes des experts recrutés dynamiquement (avec leur domaine et
  l'angle unique assigné), panneau registre 5 familles, carte de progression,
  coverage map en fin de campagne, drapeaux « revue humaine »
- Page `/revue/<id>` : le numéro de la revue, lisible, navigable par rubrique

### Options de livraison (à trancher)

| # | Option | Coût | Recommandation |
|---|---|---|---|
| 1 | Registre 5 familles + contexte roulant + carte de progression | 0 appel | **Oui, noyau V2** |
| 2 | Recruteur dynamique sur 40 profils | +2 appels | **Oui** |
| 3 | Assemblage revue (éditeur en chef) | +3 appels | **Oui** |
| 4 | Bible de style + liste noire + contrat de série | 0 appel | **Oui** |
| 5 | Grille 5 critères + checklist forme + fallback revue humaine | 0 appel | **Oui** |
| 6 | Few-shot bon/mauvais + garde-fous pathos | 0 appel | **Oui** |
| 7 | Sources par texte + champ claims | 0 appel | **Oui** |
| 8 | MinHash dedup local | 0 appel, code | **Oui** |
| 9 | Variables gelées + versionnées | 0 appel | **Oui** |
| 10 | Fact-check batch claims | +10 appels | Activable par case à cocher |
| 11 | Débat préalable (AutoGen) | +4 appels | Activable par case à cocher |
| 12 | Embeddings sémantiques (API) | coût API | Plus tard (MinHash suffit) |
| 13 | Audit global LLM | +1 appel | **Oui** |

### Plan d'implémentation (4 PRs)

1. **PR A — Moteur narratif** : registre 5 familles, résumé roulant, carte de
   progression, contexte roulant du planificateur, few-shot, garde-fous,
   variables gelées + versionnées (items 1, 4, 6, 7, 9)
2. **PR B — Recrutement dynamique + 40 domaines** : RECRUTEUR, profils,
   HUD experts dynamiques (items 2)
3. **PR C — Comité de lecture complet** : grille 5 critères, checklist forme,
   typographie française rule-based, fallback revue humaine, MinHash (items 5, 8)
4. **PR D — La Revue** : audit global, fact-check batch, éditeur en chef,
   page `/revue/`, exports magazine (items 3, 10, 13)

Chaque PR est testable indépendamment ; fusionner dans l'ordre A → B → C → D.
