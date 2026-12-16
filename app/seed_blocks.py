"""Bibliothèque de blocs de départ : patterns fiables (landing, formulaire, galerie).

Seedés pour chaque nouvel utilisateur — l'IA ne remplit ensuite que les variables.
"""
from __future__ import annotations

from .blocks import create

BASE_BLOCKS = [
    {
        "name": "landing_page_hero",
        "lang": "html",
        "template": """<!DOCTYPE html>
<html lang="fr"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{{titre}}</title>
<style>
  *{margin:0;box-sizing:border-box}
  body{font-family:system-ui,sans-serif;color:#fff;background:#16181d}
  .hero{min-height:100vh;display:flex;flex-direction:column;justify-content:center;
    align-items:center;text-align:center;padding:2rem;
    background:linear-gradient(135deg,{{couleur1}},{{couleur2}})}
  .hero h1{font-size:clamp(2rem,6vw,4rem);letter-spacing:-.02em}
  .hero p{max-width:560px;opacity:.85;margin:1rem 0 2rem}
  .cta{padding:.9rem 2.2rem;border:none;border-radius:4px;background:#fff;
    color:#111;font-weight:700;font-size:1rem;cursor:pointer;text-decoration:none}
  .badge{font-size:.75rem;letter-spacing:.2em;text-transform:uppercase;opacity:.7}
</style></head>
<body>
  <section class="hero">
    <div class="badge">{{badge}}</div>
    <h1>{{titre}}</h1>
    <p>{{accroche}}</p>
    <a class="cta" href="{{cta_lien}}">{{cta_texte}}</a>
  </section>
</body></html>""",
    },
    {
        "name": "formulaire_contact",
        "lang": "html",
        "template": """<form action="{{action_url}}" method="post" class="form-contact">
  <h2>{{titre}}</h2>
  <label>Nom<input name="nom" required></label>
  <label>Email<input name="email" type="email" required></label>
  <label>Sujet<input name="sujet" value="{{sujet_defaut}}"></label>
  <label>Message<textarea name="message" rows="5" required></textarea></label>
  <button type="submit">{{bouton}}</button>
</form>
<style>
  .form-contact{max-width:420px;display:flex;flex-direction:column;gap:.8rem;
    font-family:system-ui,sans-serif}
  .form-contact label{display:flex;flex-direction:column;gap:.3rem;font-size:.9rem}
  .form-contact input,.form-contact textarea{padding:.6rem;border:1px solid #ccc;border-radius:4px}
  .form-contact button{padding:.7rem;background:{{couleur1}};color:#fff;border:none;
    border-radius:4px;font-weight:600;cursor:pointer}
</style>""",
    },
    {
        "name": "galerie_images",
        "lang": "html",
        "template": """<section class="galerie">
  <h2>{{titre}}</h2>
  <div class="grid">
    <!-- Images locales du dossier media/images — remplacer les src -->
    <figure><img src="{{image1}}" alt="{{alt1}}"><figcaption>{{legende1}}</figcaption></figure>
    <figure><img src="{{image2}}" alt="{{alt2}}"><figcaption>{{legende2}}</figcaption></figure>
    <figure><img src="{{image3}}" alt="{{alt3}}"><figcaption>{{legende3}}</figcaption></figure>
    <figure><img src="{{image4}}" alt="{{alt4}}"><figcaption>{{legende4}}</figcaption></figure>
  </div>
</section>
<style>
  .galerie{font-family:system-ui,sans-serif;max-width:960px;margin:0 auto;padding:2rem}
  .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:1rem}
  figure{margin:0}
  img{width:100%;aspect-ratio:1;object-fit:cover;border-radius:6px}
  figcaption{font-size:.8rem;color:#666;margin-top:.3rem}
</style>""",
    },
]


def seed_user_blocks(user_id: int) -> int:
    created = 0
    for b in BASE_BLOCKS:
        try:
            create(user_id, b["name"], b["lang"], b["template"])
            created += 1
        except Exception:  # noqa: BLE001
            continue
    return created
