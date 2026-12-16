# SOCIOV1 V2 — Centre de recherche « Revue »

App locale (FastAPI + SQLite) du repo VOANH 2027. **V2 : ce n'est plus 200 textes
indépendants, c'est un numéro de revue de chercheurs produit par un comité que
l'IA recrute elle-même, nourri de sources libres, contrôlé par QCM utilisateur.**

## Lancer (Windows)

Deux façons :

1. **Tu ne télécharges que `sociov1.bat`** : double-clique, il installe tout
   (téléchargement du dossier, venv, dépendances, serveur, navigateur).
2. **Repo complet** : double-cliquer `sociov1.bat` à la racine de `SOCIOV1/`.

Serveur : http://127.0.0.1:8601 — page Admin clés API : ajouter les clés Agnes AI.

## Le flux V2 (processus renforcés — la certitude avant la vitesse)

```
0. LEECHER            sources libres SANS clé NI inscription :
                      DuckDuckGo (HTML), arXiv, PubMed, Wikipédia, Crossref
                      (mécanismes adaptés de gpt-researcher, zéro dépendance)
1. RECRUTEUR          l'IA choisit SEULE 10 experts parmi 40 domaines
                      (influenceur, militant pacifiste, dev vibe coding,
                      cyberpunk, journaliste, spécialiste TikTok, ONG…)
                      ou invente le profil qui manque
   ▶ QCM 1 (3 questions, 20 s) : angle dominant, lecteur visé, ton
2. PLANIFICATEUR      variables auto-écrites PUIS GELÉES (versionnées) ;
                      sommaire en lots avec CONTEXTE ROULANT (anti-doublon
                      inter-lots) ; chaque texte reçoit une CARTE D'ANGLE
                      (sous-question, théorie, terrain, rubrique) et la
                      CARTE DE PROGRESSION Qn-1 → Qn → Qn+1 (LongWriter)
3. RÉDACTEUR EN CHEF  bible de style + allocation + liste noire + contrat
                      de série (MetaGPT/CrewAI)
   ▶ QCM 2 (2 questions) : sommaire validé, angle à renforcer
4. 10 EXPERTS         chaque prompt contient : angle unique, progression,
                      résumé roulant du n-1, fil narratif, REGISTRE À 5
                      FAMILLES (arguments, exemples, stats, références,
                      métaphores — shared message pool) avec redundancy
                      budget, retrieve-before-write sur les sources leechées,
                      few-shot bon/mauvais, garde-fous anti-pathos
5. COMITÉ DE LECTURE  grille G-Eval 5 critères (factuel, non-redondance,
                      style, orthographe-typographie française, progression)
                      ; refus → raison injectée dans la réécriture (Reflexion)
                      ; score bas → drapeau « revue humaine »
6. FACT-CHECK option  claims par lots de 20 (FActScore-like), contradictions
                      inter-textes signalées sur le texte
7. ACCÉLÉRATEUR       variables gelées : il ne peut que resserrer la liste
                      noire et réallouer les angles
8. AUDIT GLOBAL       MinHash local (0 dépendance) : similarité par paire,
                      dedup mesurée + 1 appel : contradictions, coverage map
   ▶ QCM 3 (2 questions) : titre du numéro, rubrique d'ouverture
9. ÉDITEUR EN CHEF    assemble le NUMÉRO DE REVUE : titre, édito signé,
                      introductions de rubriques → page /revue/<id> +
                      exports HTML magazine et Markdown
```

Typographie française corrigée automatiquement (rule-based, 0 appel).

## Pages

- `/campaign/<id>` : HUD live — comité recruté, registre 5 familles, jauge,
  RPM par clé, journal, QCM intégrés, audit
- `/revue/<id>` : le numéro final lisible (édito, rubriques, crédits)
- `/export/<id>.html` et `/export/<id>.md` : exports complets
- `/keys` : admin des 10 clés (RPM individuel strict, circuit breaker)

## Crédits mécanismes

Registre partagé : MetaGPT · progression : LongWriter/AgentWrite · planification
multi-perspectives : STORM · fact-check : FActScore/SAFE · grille : G-Eval ·
réécriture : Reflexion · leecher : adapté de
[gpt-researcher](https://github.com/assafelovic/gpt-researcher) (retrievers
DuckDuckGo/arXiv/PubMed sans clé).

## Structure

```
SOCIOV1/
  sociov1.bat            lanceur Windows auto-installant
  app/
    config.py            40 domaines, budgets, seuils, QCM, few-shot
    db.py                schéma V2 (experts, registre, sources, qcm, versions)
    sources.py           leecher 5 sources libres sans clé
    minhash.py           similarité locale (dedup, 0 dépendance)
    typo.py              typographie française rule-based
    agents.py            prompts du comité + QCM statiques
    engine.py            machine à états avec pauses QCM
    revue.py             assemblage du numéro
    main.py              FastAPI : pages, API AJAX, QCM, exports
  templates/  static/    HUD + revue
  docs/SPEC-V2.md        spécification complète V2
```
