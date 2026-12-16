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
                   puis le sommaire : 200 titres/angles cohérents et progressifs
SUPERVISEUR        relit le sommaire, transmet des consignes aux ouvriers
DISPATCHEUR        assigne les textes, 10 ouvriers en parallèle, 1 ouvrier = 1 clé
OUVRIERS (×10)     écrivent ~500 mots par texte, ton fulgurant, anti-mécanique
VÉRIFICATEUR       note chaque texte /10, refuse le hors-sujet et le mécanique,
                   renvoie en réécriture (1 passe max)
ACCÉLÉRATEUR       toutes les ~50 textes, PEUT RÉÉCRIRE les variables en live
SYNTHÉTISEUR       synthèse finale + 5 actions urgentes
```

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
