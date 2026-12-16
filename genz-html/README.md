# VOANH CHAT — 1 fichier, HTML+JS, zéro Python

Chat LLM universel dans un **seul fichier `voanh-chat.html`** : aucune installation,
aucun serveur, aucune dépendance. Double-clique sur le fichier → ça marche.

## Fonctions

- **Chat LLM en streaming** (SSE) vers tout endpoint compatible OpenAI.
- **Multi-clés avec rotation automatique** : Agnes AI préremplie, plus OpenAI,
  Mistral, Groq, OpenRouter, ou un endpoint personnalisé.
- **Clés API en `localStorage` uniquement** — jamais publiées, jamais transmises
  ailleurs qu'à l'API LLM choisie.
- **Réseau mondial via GitHub** : chaque utilisateur publie son profil
  (config modèle, prompt système, prompts partagés) dans un repo registre public.
  Les autres membres parcourent la galerie et importent une config en un clic.
- **Filtre anti-fuite** : avant chaque publication, l'app scanne le profil ; si une
  clé API ou un secret est détecté, la publication est **bloquée**.
- **Auto-hébergement** : bouton « M'héberger » → publie le fichier sur ton propre
  repo GitHub et active GitHub Pages → ton chat en ligne sur
  `https://<ton-login>.github.io/voanh-chat/`, installable comme app (PWA) sur
  smartphone et PC (« Ajouter à l'écran d'accueil »).
- **Import/export JSON** : sauvegarde et partage de fichier à fichier, 100 % hors ligne possible.

## Installation

### PC (Windows / Mac / Linux)
1. Télécharge `voanh-chat.html`.
2. Double-clique → il s'ouvre dans le navigateur.

### Smartphone
Ouvre le fichier depuis un gestionnaire de fichiers (Chrome), ou mieux :
héberge-le via le bouton « M'héberger » puis ouvre l'URL GitHub Pages et
choisis « Ajouter à l'écran d'accueil ».

### Réglages (2 minutes)
1. **Clé API** : onglet Réglages → choisis un provider, colle ta clé. Tester possible.
2. **GitHub (pour le réseau)** : crée un compte sur [github.com/signup](https://github.com/signup),
   puis un **Personal Access Token fine-grained**
   (Settings → Developer settings → Fine-grained tokens) avec :
   - **Contents : Read and Write** sur les repos sélectionnés (le registre + ton repo d'hébergement),
   - **Pages : Read and Write** si tu veux l'activation automatique de GitHub Pages,
   - **jamais** l'accès à tous les repos.
   Colle le PAT dans Réglages → « Connecter ».

## Registre mondial

Par défaut : `LaurentVoanhcool/voanh2027-registry` (modifiable dans l'onglet Réseau).
- « Créer le registre » : le crée sur ton compte si tu veux ton propre registre.
- « Publier mon profil » : écrit `users/<ton-login>.json` (sans aucune clé).
- « Signaler » : ouvre une issue dans le repo registre → le owner peut retirer un profil.

Format d'un profil :

```json
{
  "app": "voanh-chat", "v": 1,
  "login": "…", "name": "…", "avatar": "…", "updated": "…",
  "config": { "provider": "agnes", "baseUrl": "https://…/v1", "model": "agnes-3.0-flash",
              "temperature": 0.7, "system": "…" },
  "prompts": [ { "title": "…", "text": "…" } ]
}
```

## Limites connues

- **Pas de temps réel** : la galerie lit le registre à la demande (pull), pas de push instantané.
- **CORS** : l'app appelle les API LLM directement depuis le navigateur ; OpenAI,
  Mistral, Groq, OpenRouter l'autorisent. Si ton provider bloque les appels navigateur,
  utilise un autre endpoint (champ « Personnalisé »). N'utilise jamais de proxy CORS
  public avec une clé API : la clé fuirait.
- **PWA complète** : l'installation « vraie app » nécessite GitHub Pages (HTTPS) ;
  en local (`file://`), le chat fonctionne mais pas l'installation.
- Le localStorage en `file://` est partagé entre les fichiers locaux du navigateur ;
  le mode GitHub Pages est le mode recommandé.

## Évolutions prévues (v2)

- Partage de blocs templates et de styles d'images (comme voanh2027).
- Registre fédéré : plusieurs registres interchangeables.
- Mémoire par tiroir portée par le profil.
