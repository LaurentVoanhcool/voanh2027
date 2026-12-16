# SOCIOV1 — Centre de recherche sociologique

Application autonome (FastAPI + SQLite, 100 % locale) du repo VOANH 2027.
Spécialité : **changement climatique, justice environnementale, actions urgentes**.

Ce n'est pas un chat : tu écris **un sujet précis**, le centre produit une
recherche complète de **200 textes** en bulk, et tu regardes tout le monde
travailler en direct (AJAX, HUD cyberpunk).

## Lancer (Windows)

Deux façons :

1. **Tu ne télécharges que `sociov1.bat`** (dans un dossier vide de préférence) :
   double-clique dessus, il installe tout lui-même — téléchargement du dossier
   SOCIOV1 depuis GitHub, venv, dépendances, serveur, navigateur. Relancer
   ensuite le même fichier suffit.
2. **Repo complet** : double-cliquer `sociov1.bat` à la racine de `SOCIOV1/`.

Serveur : http://127.0.0.1:8601

## Première étape

Page **Admin clés API** : ajouter les clés Agnes AI (`apihub.agnes-ai.com/v1`).
Chaque clé = un ouvrier. Le dispatcher respecte le **RPM individuel de chaque
clé** (fenêtre glissante 60 s, paramétrable par clé), 1 requête simultanée par
clé, circuit breaker avec quarantaine sur échecs répétés, fallback de modèle
automatique.

## Le pipeline (hérité du pipeline VOANH du repo)

```
PLANIFICATEUR      écrit LUI-MÊME ses variables de travail (auto-programmation)
                   puis le sommaire : 200 titres/angles cohérents, progressifs
                   et non redondants (un angle = un mécanisme/territoire/acteur
                   nouveau)
SUPERVISEUR        relit le sommaire, transmet des consignes aux ouvriers
DISPATCHEUR        assigne les textes, 10 ouvriers en parallèle, 1 ouvrier = 1 clé
OUVRIERS (×10)     ~500 mots par texte, style presse d'enquête. Règle d'or
                   anti-redondance : une idée = un développement unique, et le
                   REGISTRE des formules déjà utilisées dans la campagne leur
                   est transmis (interdiction de les réutiliser). Rigueur
                   factuelle : pas de statistique inventée, théoriciens cités
                   uniquement expliqués et utiles (2 max par texte)
VÉRIFICATEUR       note chaque texte avec une GRILLE /10 (pertinence 0-3,
                   non-répétition 0-3, style presse 0-2, rigueur 0-2), refuse le
                   hors-sujet, le mécanique, le pathos en rafale ET les
                   coquilles → réécriture (1 passe max). Extrait les formules
                   marquantes de chaque texte pour alimenter le registre
ACCÉLÉRATEUR       toutes les ~50 textes, PEUT RÉÉCRIRE les variables en live
                   (notamment pour forcer un déplacement d'angle si la campagne
                   tourne en boucle)
SYNTHÉTISEUR       synthèse finale + 5 actions urgentes
```

Chaque texte validé porte sa note **justifiée** (visible dans la modale de
lecture et les exports).

## Voir en live (`/campaign/<id>`)

- jauge de progression 0/200, phase en cours
- RPM consommé / limite pour **chaque clé**
- panneau « variables auto-générées » (l'IA se programme par le haut)
- cartes des 10 ouvriers : qui écrit quoi, maintenant
- journal d'événements en direct, textes qui s'écrivent en typewriting
- lecture de chaque texte dans une modale

## Récupérer la recherche

- `/research/<id>` : les 200 textes navigables + recherche plein-texte
- `/export/<id>.md` : export Markdown complet (sommaire + textes + synthèse)
- `/export/<id>.html` : export HTML paginé prêt à partager

## Structure

```
SOCIOV1/
  sociov1.bat          lanceur Windows
  requirements.txt
  app/
    config.py          constantes (modèles Agnes, RPM, règles anti-mécanique)
    db.py              SQLite (clés, campagnes, sommaire, textes, événements, variables)
    dispatcher.py      pool de clés, RPM individuel, circuit breaker
    agents.py          rôles et prompts du pipeline
    engine.py          moteur de campagne (tâche de fond asyncio)
    main.py            FastAPI : pages + API AJAX + exports
  templates/           HUD (base, index, campaign, research, keys)
  static/              css/hud.css, js/hud.js (polling 2 s, typewriting)
```
