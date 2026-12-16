"""VOANH 2027 — V1 LIGHT : un seul chat, tout se fait dans le chat.

- Inscription : pseudo + clés API multi-lignes.
- L'IA route elle-même : elle analyse la requête, vérifie ses patterns
  (simple, débat, pipeline, jury, parallèle, pipeline VOANH), ses presets
  et ses outils, puis propose les 5 meilleurs workflows. L'utilisateur
  clique, l'IA exécute.
- Les réponses sont rendues en HTML propre. Par défaut, une image est
  toujours générée en plus (taille paramétrable, 1024x1024 par défaut).
- Dashboard conservé ; pages Blocs et Images retirées.
"""
from __future__ import annotations

import base64
import json
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import agents, bulk, config, security
from .db import db, init_db
from .dispatcher import dispatcher
from .memory import build_context

BASE = Path(__file__).resolve().parent.parent
config.ensure_dirs()
templates = Jinja2Templates(directory=str(BASE / "templates"))

app = FastAPI(title="VOANH 2027 LIGHT")
app.mount("/static", StaticFiles(directory=str(BASE / "static")), name="static")
app.mount("/media", StaticFiles(directory=str(config.MEDIA_DIR)), name="media")

PATTERNS = [
    ("simple", "Simple — réponse directe"),
    ("debate", "Débat — 2+ agents se confrontent"),
    ("pipeline", "Pipeline — rédacteur → critique → correcteur"),
    ("jury", "Jury — plusieurs propositions, un verdict"),
    ("parallel", "Parallèle — brainstorm multi-agents"),
    ("voanh", "Pipeline VOANH — plan → ouvriers → vérif → accélérateur"),
]


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception):
    """Toute erreur renvoie du JSON lisible (jamais un HTML 'Internal Server Error')."""
    return JSONResponse(status_code=500, content={"detail": f"Erreur serveur : {exc}"})


def ctx(request: Request, **extra) -> dict:
    user = security.current_user(request)
    return {"request": request, "user": user, **extra}


def _size_options(conn) -> list[dict]:
    return [
        {"label": "Petit (512x512)", "value": "512x512"},
        {"label": "Moyen 1K (1024x1024) — défaut", "value": "1024x1024"},
        {"label": "Grand 9:16 (1024x1792)", "value": "1024x1792"},
        {"label": "Grand 16:9 (1792x1024)", "value": "1792x1024"},
    ]


# =====================================================================
#  Pages
# =====================================================================

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    user = security.current_user(request)
    if not user:
        conn = db()
        return templates.TemplateResponse(request, "light_login.html",
            ctx(request, sizes=_size_options(conn)))
    conn = db()
    drawers = conn.execute(
        "SELECT id, name FROM drawers WHERE user_id = ? ORDER BY id", (user["id"],)
    ).fetchall()
    return templates.TemplateResponse(request, "light.html",
        ctx(request, sizes=_size_options(conn), drawers=[dict(d) for d in drawers]))


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request):
    if not security.current_user(request):
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse(request, "light_dashboard.html", ctx(request))


@app.get("/health")
def health():
    return {"ok": True, "app": "VOANH 2027 LIGHT"}


# =====================================================================
#  Comptes (pseudo + clés multi-lignes) — même base que la version complète
# =====================================================================

async def _json_body(request: Request) -> dict:
    try:
        return await request.json()
    except Exception:  # noqa: BLE001
        form = await request.form()
        return dict(form)


@app.post("/api/light/login")
async def light_login(request: Request):
    body = await _json_body(request)
    username = body.get("username") or ""
    password = body.get("password") or ""
    conn = db()
    row = conn.execute("SELECT id, password_hash FROM users WHERE username = ? OR email = ?",
                       (username, username)).fetchone()
    if not row or not security.verify_password(password, row["password_hash"]):
        raise HTTPException(401, "Identifiants invalides")
    token = security.create_session(row["id"])
    resp = JSONResponse({"ok": True})
    resp.set_cookie(security.SESSION_COOKIE, token, httponly=True, samesite="lax")
    return resp


@app.post("/api/light/register")
async def register(request: Request):
    body = await _json_body(request)
    username = (body.get("username") or "").strip()
    password = body.get("password") or ""
    keys_text = body.get("keys_text") or ""
    conn = db()
    if len(username) < 2 or len(password) < 4:
        raise HTTPException(400, "Pseudo (2+) et mot de passe (4+) requis")
    if conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
        raise HTTPException(400, "Pseudo déjà pris")
    role = "admin" if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0 else "user"
    cur = conn.execute(
        "INSERT INTO users(username, password_hash, role) VALUES (?, ?, ?)",
        (username, security.hash_password(password), role),
    )
    user_id = cur.lastrowid
    keys_added = 0
    for line in (keys_text or "").replace("\r", "").split("\n"):
        key = line.strip()
        if len(key) >= 20:
            try:
                conn.execute("INSERT OR IGNORE INTO api_keys(user_id, label, api_key)"
                             " VALUES (?, ?, ?)", (user_id, f"Clé {keys_added + 1}", key))
                keys_added += 1
            except Exception:  # noqa: BLE001
                continue
    conn.execute("INSERT INTO drawers(user_id, name, description)"
                 " VALUES (?, 'Principal', 'Tiroir principal de la version LIGHT')",
                 (user_id,))
    conn.commit()
    token = security.create_session(user_id)
    resp = JSONResponse({"ok": True, "keys_added": keys_added})
    resp.set_cookie(security.SESSION_COOKIE, token, httponly=True, samesite="lax")
    return resp


@app.post("/api/logout")
def logout(request: Request):
    token = request.cookies.get(security.SESSION_COOKIE)
    if token:
        security.destroy_session(token)
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(security.SESSION_COOKIE)
    return resp


# =====================================================================
#  Routing automatique : l'IA propose les 5 meilleurs workflows
# =====================================================================

@app.post("/api/light/ask")
async def light_ask(request: Request):
    user = security.require_user(request)
    form = await request.json()
    drawer_id = int(form.get("drawer_id", 0))
    message = (form.get("message") or "").strip()
    image_dataurl = form.get("image")
    if not message and not image_dataurl:
        raise HTTPException(400, "Message vide")
    conn = db()

    image_path = _save_upload(image_dataurl)
    conn.execute(
        "INSERT INTO messages(drawer_id, role, content, kind, meta_json)"
        " VALUES (?, 'user', ?, ?, ?)",
        (drawer_id, message or "(image jointe)",
         "image_user" if image_path else "text",
         json.dumps({"image": image_path}, ensure_ascii=False) if image_path else "{}"),
    )
    conn.commit()

    presets = conn.execute(
        "SELECT slug, name, description FROM presets WHERE category='agent' LIMIT 16"
    ).fetchall()
    tools = conn.execute(
        "SELECT slug, name, description FROM presets WHERE category='tool' LIMIT 10"
    ).fetchall()
    catalog = (
        "PATTERNS: " + "; ".join(f"{s} = {n}" for s, n in PATTERNS) + "\n"
        + "PRESETS: " + "; ".join(f"{r['slug']} = {r['name']}" for r in presets) + "\n"
        + "OUTILS: " + "; ".join(f"{r['slug']} = {r['name']}" for r in tools)
    )
    history = build_context(drawer_id, user["id"])
    history.append({"role": "user", "content":
        f"Requête de l'utilisateur : {message or '(image jointe, décris-la)'}\n\n"
        f"Catalogue disponible :\n{catalog}\n\n"
        'Choisis les 5 MEILLEURS workflows pour cette requête. Réponds UNIQUEMENT en JSON : '
        '{"analyse": "1 phrase sur ce que veut l\'utilisateur", "top5": ['
        '{"kind": "pattern|preset|tool", "slug": "...", "name": "...", "why": "courte raison"}]}'})
    raw = await dispatcher.chat(history, max_tokens=700, user_id=user["id"])
    try:
        s, e = raw.find("{"), raw.rfind("}")
        plan = json.loads(raw[s:e + 1])
    except (ValueError, TypeError):
        plan = {"analyse": raw[:200], "top5": [
            {"kind": "pattern", "slug": "simple", "name": "Simple", "why": "Choix sûr"}]}
    proposals = [p for p in plan.get("top5", [])[:5] if isinstance(p, dict)]
    return {"ok": True, "analyse": plan.get("analyse", ""), "proposals": proposals,
            "message": message, "image_path": image_path}


@app.post("/api/light/execute")
async def light_execute(request: Request):
    """Exécute le workflow choisi, répond en HTML propre + image (par défaut)."""
    user = security.require_user(request)
    form = await request.json()
    drawer_id = int(form.get("drawer_id", 0))
    kind = form.get("kind", "pattern")
    slug = form.get("slug", "simple")
    message = (form.get("message") or "").strip()
    size = form.get("size", "1024x1024")
    want_image = bool(form.get("image_enabled", True))
    conn = db()
    drawer = conn.execute("SELECT * FROM drawers WHERE id = ? AND user_id = ?",
                          (drawer_id, user["id"])).fetchone()
    if not drawer:
        raise HTTPException(404, "Tiroir introuvable")

    tool_config = None
    preset_config = None
    if kind == "tool":
        row = conn.execute("SELECT config_json FROM presets WHERE category='tool' AND slug=?",
                           (slug,)).fetchone()
        if row:
            tool_config = json.loads(row["config_json"] or "{}")
    elif kind == "preset":
        row = conn.execute("SELECT config_json FROM presets WHERE category='agent' AND slug=?",
                           (slug,)).fetchone()
        if row:
            preset_config = json.loads(row["config_json"] or "{}")

    effective = message
    if tool_config:
        if tool_config.get("mode") == "storyboard":
            items = tool_config.get("items", [])
            effective = ("Décline la scène en storyboard avec ces plans : "
                         + ", ".join(items) + f". Donne un prompt image par plan.\nScène : {message}")
        elif tool_config.get("prefix"):
            effective = tool_config["prefix"] + message

    if kind == "pattern" and slug == "simple" or kind == "tool":
        history = build_context(drawer_id, user["id"])
        history.append({"role": "system", "content":
            "Réponds en HTML PROPRE et léger uniquement : <h3>, <p>, <ul>/<li>, <strong>, "
            "<code>. Pas de markdown, pas de <html>/<body>, style sobre lisible."})
        history.append({"role": "user", "content": effective})
        reply = await dispatcher.chat(history, user_id=user["id"],
                                      temperature=drawer["temperature"] or 0.7,
                                      model=drawer["model"] or None)
        result = {"pattern": slug, "steps": [], "final": reply}
    else:
        pattern = slug if kind == "pattern" else (preset_config or {}).get("pattern", "pipeline")
        result = await agents.run_pattern(user["id"], drawer_id, effective, pattern,
                                          preset_config)
    final = result.get("final") or result["steps"][-1]["output"]

    if kind not in ("pattern",) or slug != "simple":
        try:
            final = await dispatcher.chat([
                {"role": "system", "content": "Convertis ce texte en HTML propre et léger "
                 "(<h3>, <p>, <ul>/<li>, <strong>, <code>). Pas de markdown, pas de balises "
                 "html/body. Ne perds aucune information."},
                {"role": "user", "content": final[:6000]},
            ], max_tokens=2000, user_id=user["id"])
        except Exception:  # noqa: BLE001
            pass

    conn.execute(
        "INSERT INTO messages(drawer_id, role, content, kind, meta_json)"
        " VALUES (?, 'assistant', ?, 'html', ?)",
        (drawer_id, final,
         json.dumps({"pattern": result["pattern"], "html": True,
                     "steps": result.get("steps", [])}, ensure_ascii=False)),
    )
    conn.commit()

    image_url = None
    if want_image and final:
        image_url = await _generate_reply_image(user["id"], drawer_id, final, size)

    return {"ok": True, "html": final, "pattern": result["pattern"],
            "steps": result.get("steps", []), "image": image_url}


def _save_upload(image_dataurl: str | None) -> str | None:
    if not image_dataurl or not image_dataurl.startswith("data:image/"):
        return None
    try:
        header, b64 = image_dataurl.split(",", 1)
        raw = base64.b64decode(b64)
        ext = "png" if "png" in header else "jpg"
        name = f"{int(time.time())}_{uuid.uuid4().hex[:8]}.{ext}"
        updir = config.MEDIA_DIR / "uploads"
        updir.mkdir(parents=True, exist_ok=True)
        (updir / name).write_bytes(raw)
        return f"media/uploads/{name}"
    except Exception:  # noqa: BLE001
        return None


async def _generate_reply_image(user_id: int, drawer_id: int, reply: str,
                                size: str) -> str | None:
    """Image toujours créée en plus ; repli auto vers 1024x1024 si taille refusée."""
    conn = db()
    for attempt_size in (size, "1024x1024"):
        try:
            iprompt = await dispatcher.chat([
                {"role": "system", "content": "Converts this into ONE vivid English image"
                 " prompt (max 60 words). Return ONLY the prompt."},
                {"role": "user", "content": reply[:800]},
            ], max_tokens=120, user_id=user_id)
            data, model = await dispatcher.image(iprompt, attempt_size, user_id=user_id)
            path = bulk.save_image_bytes(data)
            conn.execute(
                "INSERT INTO images(job_id, user_id, prompt, style_slug, model, file_path)"
                " VALUES (NULL, ?, ?, NULL, ?, ?)", (user_id, iprompt, model, path))
            conn.execute(
                "INSERT INTO messages(drawer_id, role, content, kind, meta_json)"
                " VALUES (?, 'assistant', ?, 'image', ?)",
                (drawer_id, iprompt, json.dumps({"image": "/" + path, "auto": True},
                                                ensure_ascii=False)))
            conn.commit()
            return "/" + path
        except Exception:  # noqa: BLE001
            continue
    return None


# API complète (drawers, messages, mémoire, stats, clés, évolution) réutilisée :
# montée en dernier, donc les routes LIGHT ci-dessus restent prioritaires.
from .main import app as full_api  # noqa: E402

app.mount("/", full_api)
