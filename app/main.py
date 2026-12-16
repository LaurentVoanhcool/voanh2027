"""VOANH 2027 — application FastAPI (routes pages + API JSON)."""
from __future__ import annotations

import asyncio
import base64
import json
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import agents, blocks, bulk, config, security
from .db import db, init_db
from .dispatcher import dispatcher, key_stats_snapshot
from .memory import build_context, extract_lessons, maybe_summarize
from .seed_blocks import seed_user_blocks
import SOCIO.routes as socio_routes

BASE = Path(__file__).resolve().parent.parent
config.ensure_dirs()
templates = Jinja2Templates(directory=str(BASE / "templates"))

app = FastAPI(title="VOANH 2027")
app.mount("/static", StaticFiles(directory=str(BASE / "static")), name="static")
app.mount("/media", StaticFiles(directory=str(config.MEDIA_DIR)), name="media")
app.mount("/socio", socio_routes.socio_app)


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception):
    """Toute erreur renvoie du JSON lisible (jamais le HTML 'Internal Server Error')."""
    return JSONResponse(status_code=500, content={"detail": f"Erreur serveur : {exc}"})


def ctx(request: Request, **extra) -> dict:
    user = security.current_user(request)
    return {"request": request, "user": user, **extra}


# =====================================================================
#  Pages
# =====================================================================

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    user = security.current_user(request)
    if not user:
        return templates.TemplateResponse(request, "login.html", ctx(request))
    if not user["onboarding_done"]:
        return templates.TemplateResponse(request, "onboarding.html", ctx(request))
    return templates.TemplateResponse(request, "chat.html", ctx(request))


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request):
    if not security.current_user(request):
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse(request, "dashboard.html", ctx(request))


@app.get("/images", response_class=HTMLResponse)
def images_page(request: Request):
    if not security.current_user(request):
        return RedirectResponse("/", status_code=302)
    conn = db()
    styles = conn.execute("SELECT slug, name FROM image_styles WHERE active = 1").fetchall()
    return templates.TemplateResponse(request, "images.html",
                                      ctx(request, styles=[dict(s) for s in styles]))


@app.get("/blocks", response_class=HTMLResponse)
def blocks_page(request: Request):
    if not security.current_user(request):
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse(request, "blocks.html", ctx(request))


@app.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request):
    try:
        security.require_admin(request)
    except HTTPException:
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse(request, "admin.html", ctx(request))


# =====================================================================
#  Auth + onboarding
# =====================================================================

def _insert_user_keys(user_id: int, keys_text: str | None) -> int:
    """Insère les clés collées (une par ligne) pour un utilisateur. Autant qu'il veut."""
    if not keys_text:
        return 0
    added = 0
    conn = db()
    for line in keys_text.replace("\r", "").split("\n"):
        key = line.strip()
        if len(key) < 20:
            continue
        try:
            conn.execute(
                "INSERT OR IGNORE INTO api_keys(user_id, label, api_key) VALUES (?, ?, ?)",
                (user_id, f"Clé {added + 1}", key),
            )
            added += 1
        except Exception:  # noqa: BLE001
            continue
    if added:
        conn.commit()
    return added


@app.post("/api/register")
def register(username: str = Form(...), password: str = Form(...),
             email: str = Form(""), keys_text: str = Form("")):
    conn = db()
    if len(username) < 2 or len(password) < 4:
        raise HTTPException(400, "Pseudo (2+) et mot de passe (4+) requis")
    if conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
        raise HTTPException(400, "Pseudo déjà pris")
    role = "admin" if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0 else "user"
    cur = conn.execute(
        "INSERT INTO users(username, email, password_hash, role) VALUES (?, ?, ?, ?)",
        (username, email or None, security.hash_password(password), role),
    )
    conn.commit()
    _insert_user_keys(cur.lastrowid, keys_text)
    seed_user_blocks(cur.lastrowid)
    token = security.create_session(cur.lastrowid)
    resp = JSONResponse({"ok": True, "username": username})
    resp.set_cookie(security.SESSION_COOKIE, token, httponly=True, samesite="lax")
    return resp


@app.post("/api/login")
def login(username: str = Form(...), password: str = Form(...)):
    conn = db()
    row = conn.execute("SELECT id, password_hash FROM users WHERE username = ? OR email = ?",
                       (username, username)).fetchone()
    if not row or not security.verify_password(password, row["password_hash"]):
        raise HTTPException(401, "Identifiants invalides")
    token = security.create_session(row["id"])
    resp = JSONResponse({"ok": True})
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


@app.post("/api/onboarding")
async def onboarding(request: Request):
    user = security.require_user(request)
    form = await request.json()
    conn = db()
    identity = form.get("identity", "")
    activity = form.get("activity", "")
    wants = form.get("wants", "")

    _insert_user_keys(user["id"], form.get("keys"))
    n_keys = conn.execute(
        "SELECT COUNT(*) FROM api_keys WHERE active = 1 AND (user_id = ? OR user_id IS NULL)",
        (user["id"],),
    ).fetchone()[0]
    if n_keys == 0:
        raise HTTPException(
            400,
            "Aucune clé Agnes configurée : l'IA ne peut pas encore créer ton espace. "
            "Va dans Admin → Clés API, ajoute au moins une clé, puis reviens ici.",
        )

    profile = {"identite": identity, "activite": activity, "objectifs": wants}
    try:
        plan_raw = await dispatcher.chat([
            {"role": "system", "content": "Tu configures l'espace de travail VOANH 2027 d'un"
             " nouvel utilisateur. Réponds UNIQUEMENT en JSON :"
             ' {"drawer": "nom du tiroir principal", "drawer_desc": "description",'
             ' "agents": [{"name": "...", "role": "worker|master|critic", "persona": "..."}],'
             ' "widgets": ["..."], "greeting": "message daccueil court"}'
             " — 2 à 4 agents adaptés à son activité."},
            {"role": "user", "content": f"Qui : {identity}\nActivité : {activity}\nObjectifs : {wants}"},
        ], max_tokens=700, user_id=user["id"])
        s, e = plan_raw.find("{"), plan_raw.rfind("}")
        plan = json.loads(plan_raw[s:e + 1])
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"L'IA n'a pas répondu : {exc}")

    cur = conn.execute(
        "INSERT INTO drawers(user_id, name, description) VALUES (?, ?, ?)",
        (user["id"], plan.get("drawer", "Principal"), plan.get("drawer_desc", "")),
    )
    drawer_id = cur.lastrowid
    for a in plan.get("agents", [])[:6]:
        conn.execute(
            "INSERT INTO agents(user_id, name, role, persona, drawer_id) VALUES (?, ?, ?, ?, ?)",
            (user["id"], a.get("name", "Agent"), a.get("role", "worker"),
             a.get("persona", ""), drawer_id),
        )
    conn.execute("UPDATE users SET profile_json = ?, onboarding_done = 1 WHERE id = ?",
                 (json.dumps(profile, ensure_ascii=False), user["id"]))
    conn.execute(
        "INSERT INTO evolution_log(user_id, kind, content) VALUES (?, 'onboarding', ?)",
        (user["id"], f"Espace créé : {plan.get('drawer', 'Principal')}"),
    )
    conn.commit()
    return {"ok": True, "plan": plan, "drawer_id": drawer_id}


# =====================================================================
#  Chat + tiroirs
# =====================================================================

@app.get("/api/drawers")
def list_drawers(request: Request):
    user = security.require_user(request)
    rows = db().execute(
        "SELECT d.*, (SELECT COUNT(*) FROM messages m WHERE m.drawer_id = d.id) AS msg_count"
        " FROM drawers d WHERE d.user_id = ? ORDER BY d.id", (user["id"],),
    ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/drawers")
async def create_drawer(request: Request):
    user = security.require_user(request)
    form = await request.json()
    cur = db().execute(
        "INSERT INTO drawers(user_id, name, description) VALUES (?, ?, ?)",
        (user["id"], form.get("name", "Nouveau tiroir"), form.get("description", "")),
    )
    db().commit()
    return {"ok": True, "id": cur.lastrowid}


@app.get("/api/drawers/{drawer_id}/messages")
def list_messages(drawer_id: int, request: Request):
    user = security.require_user(request)
    rows = db().execute(
        "SELECT id, role, content, kind, meta_json, created_at FROM messages"
        " WHERE drawer_id = ? ORDER BY id LIMIT 500", (drawer_id,),
    ).fetchall()
    drawer = db().execute("SELECT user_id FROM drawers WHERE id = ?", (drawer_id,)).fetchone()
    if not drawer or drawer["user_id"] != user["id"]:
        raise HTTPException(404, "Tiroir introuvable")
    return [dict(r) for r in rows]


@app.post("/api/chat")
async def chat(request: Request):
    user = security.require_user(request)
    form = await request.json()
    drawer_id = int(form.get("drawer_id", 0))
    message = (form.get("message") or "").strip()
    pattern = form.get("pattern") or "single"
    preset_slug = form.get("preset")
    tool_slug = form.get("tool")
    image_dataurl = form.get("image")
    if not message and not image_dataurl:
        raise HTTPException(400, "Message vide")

    conn = db()
    drawer_row = conn.execute("SELECT * FROM drawers WHERE id = ? AND user_id = ?",
                              (drawer_id, user["id"])).fetchone()
    if not drawer_row:
        raise HTTPException(404, "Tiroir introuvable")

    # --- Image jointe (img→txt) : sauvegarde locale puis analyse multi-modale ---
    image_path = None
    if image_dataurl and image_dataurl.startswith("data:image/"):
        try:
            header, b64 = image_dataurl.split(",", 1)
            raw = base64.b64decode(b64)
            ext = "png" if "png" in header else "jpg"
            name = f"{int(time.time())}_{uuid.uuid4().hex[:8]}.{ext}"
            updir = config.MEDIA_DIR / "uploads"
            updir.mkdir(parents=True, exist_ok=True)
            (updir / name).write_bytes(raw)
            image_path = f"media/uploads/{name}"
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(400, f"Image invalide : {exc}")
    elif image_dataurl:
        raise HTTPException(400, "Seules les images sont acceptées")

    conn.execute(
        "INSERT INTO messages(drawer_id, role, content, kind, meta_json)"
        " VALUES (?, 'user', ?, ?, ?)",
        (drawer_id, message or "(image jointe)",
         "image_user" if image_path else "text",
         json.dumps({"image": image_path}, ensure_ascii=False) if image_path else "{}"),
    )
    conn.commit()

    preset_config = None
    if preset_slug:
        row = conn.execute("SELECT config_json FROM presets WHERE category='agent' AND slug=?",
                           (preset_slug,)).fetchone()
        if row:
            preset_config = json.loads(row["config_json"] or "{}")

    tool_config = None
    if tool_slug:
        row = conn.execute("SELECT config_json FROM presets WHERE category='tool' AND slug=?",
                           (tool_slug,)).fetchone()
        if row:
            tool_config = json.loads(row["config_json"] or "{}")

    effective_message = message
    if tool_config and message:
        if tool_config.get("mode") == "storyboard":
            items = tool_config.get("items", [])
            effective_message = (
                "Décline la scène suivante en storyboard avec exactement ces plans : "
                + ", ".join(items)
                + f". Pour chaque plan, donne un prompt image anglais prêt à générer.\nScène : {message}"
            )
        elif tool_config.get("prefix"):
            effective_message = tool_config["prefix"] + message

    if pattern in ("single",) and not preset_slug:
        history = build_context(drawer_id, user["id"])
        if image_path:
            dataurl = "data:image/png;base64," + base64.b64encode(
                (BASE / image_path).read_bytes()).decode()
            history.append({"role": "user", "content": [
                {"type": "text", "text": effective_message or "Décris et analyse cette image en détail."},
                {"type": "image_url", "image_url": {"url": dataurl}},
            ]})
        else:
            history.append({"role": "user", "content": effective_message})
        reply = await dispatcher.chat(
            history, user_id=user["id"],
            temperature=drawer_row["temperature"] if drawer_row["temperature"] is not None else 0.7,
            model=drawer_row["model"] or None,
        )
        result = {"pattern": "single", "steps": [], "final": reply}
    else:
        result = await agents.run_pattern(user["id"], drawer_id, effective_message, pattern,
                                          preset_config)
    reply = result.get("final") or result["steps"][-1]["output"]

    conn.execute(
        "INSERT INTO messages(drawer_id, role, content, kind, meta_json)"
        " VALUES (?, 'assistant', ?, ?, ?)",
        (drawer_id, reply, "text",
         json.dumps({"pattern": result["pattern"], "steps": result.get("steps", [])},
                    ensure_ascii=False)),
    )
    conn.commit()

    # --- Mode auto : l'IA génère une image à partir du contexte de sa réponse ---
    auto_image = None
    drawer_auto = (drawer_row["auto_image"] or 0) == 1
    if (drawer_auto or config.get_setting(conn, "auto_image_mode", "0") == "1") \
            and len(reply) > 60:
        try:
            iprompt = await dispatcher.chat([
                {"role": "system", "content": "Converts this into ONE vivid English image"
                 " prompt (max 60 words). Return ONLY the prompt."},
                {"role": "user", "content": reply[:800]},
            ], max_tokens=120, user_id=user["id"])
            data, model = await dispatcher.image(iprompt, "1024x1024", user_id=user["id"])
            path = bulk.save_image_bytes(data)
            conn.execute(
                "INSERT INTO images(job_id, user_id, prompt, style_slug, model, file_path)"
                " VALUES (NULL, ?, ?, NULL, ?, ?)",
                (user["id"], iprompt, model, path),
            )
            conn.execute(
                "INSERT INTO messages(drawer_id, role, content, kind, meta_json)"
                " VALUES (?, 'assistant', ?, 'image', ?)",
                (drawer_id, iprompt,
                 json.dumps({"image": "/" + path, "auto": True}, ensure_ascii=False)),
            )
            conn.commit()
            auto_image = "/" + path
        except Exception:  # noqa: BLE001
            pass

    # --- Outil Storyboard : génère réellement les images de chaque plan ---
    storyboard_images = []
    if tool_config and tool_config.get("mode") == "storyboard" and message:
        try:
            items = tool_config.get("items", [])[:6]
            plan_prompts = await asyncio.gather(*[
                dispatcher.chat([
                    {"role": "system", "content": "Converts the scene into ONE English"
                     " image prompt (max 60 words) for this camera framing: " + it
                     + ". Return ONLY the prompt."},
                    {"role": "user", "content": message},
                ], max_tokens=120, user_id=user["id"]) for it in items
            ], return_exceptions=True)
            prompts = [p for p in plan_prompts if isinstance(p, str)]

            def save_one(prompt: str, data: bytes, model: str, error):
                if error:
                    return
                path = bulk.save_image_bytes(data)
                conn2 = db()
                conn2.execute(
                    "INSERT INTO images(job_id, user_id, prompt, style_slug, model, file_path)"
                    " VALUES (NULL, ?, ?, NULL, ?, ?)", (user["id"], prompt, model, path))
                conn2.execute(
                    "INSERT INTO messages(drawer_id, role, content, kind, meta_json)"
                    " VALUES (?, 'assistant', ?, 'image', ?)",
                    (drawer_id, prompt,
                     json.dumps({"image": "/" + path, "auto": True,
                                 "storyboard": True}, ensure_ascii=False)))
                conn2.commit()
                storyboard_images.append("/" + path)

            await dispatcher.parallel_images(prompts, "1024x1792", save_one,
                                             user_id=user["id"])
        except Exception:  # noqa: BLE001
            pass

    asyncio.ensure_future(maybe_summarize(drawer_id))
    return {"ok": True, "reply": reply, "pattern": result["pattern"],
            "steps": result.get("steps", []), "avg_score": result.get("avg_score"),
            "image_path": image_path, "auto_image": auto_image,
            "storyboard_images": storyboard_images}


@app.post("/api/drawers/{drawer_id}/qcm")
async def make_qcm(drawer_id: int, request: Request):
    """QCM généré par l'IA depuis le contexte du tiroir."""
    user = security.require_user(request)
    history = build_context(drawer_id, user["id"])
    history.append({"role": "user", "content":
        "Génère UN QCM pour tester/sonder l'utilisateur sur ce qui précède. Réponds "
        'UNIQUEMENT en JSON : {"question": "...", "options": ["A", "B", "C", "D"]}'})
    raw = await dispatcher.chat(history, max_tokens=400, user_id=user["id"])
    try:
        s, e = raw.find("{"), raw.rfind("}")
        qcm = json.loads(raw[s:e + 1])
    except (ValueError, TypeError):
        raise HTTPException(502, "QCM illisible, réessaie")
    conn = db()
    conn.execute(
        "INSERT INTO messages(drawer_id, role, content, kind, meta_json)"
        " VALUES (?, 'assistant', ?, 'qcm', ?)",
        (drawer_id, qcm.get("question", ""),
         json.dumps(qcm, ensure_ascii=False)),
    )
    conn.commit()
    return {"ok": True, "qcm": qcm}


@app.post("/api/drawers/{drawer_id}/learn")
async def learn(drawer_id: int, request: Request):
    user = security.require_user(request)
    lessons = await extract_lessons(drawer_id, user["id"])
    return {"ok": True, "lessons": lessons}


@app.patch("/api/drawers/{drawer_id}")
async def update_drawer(drawer_id: int, request: Request):
    """Paramétrage par tiroir : persona, modèle, température, image auto."""
    user = security.require_user(request)
    form = await request.json()
    conn = db()
    row = conn.execute("SELECT id FROM drawers WHERE id = ? AND user_id = ?",
                       (drawer_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404, "Tiroir introuvable")
    updates, values = [], []
    for field in ("name", "description", "persona", "model", "summary"):
        if field in form:
            updates.append(f"{field} = ?")
            values.append(form[field])
    if "temperature" in form:
        updates.append("temperature = ?")
        values.append(max(0.0, min(2.0, float(form["temperature"] or 0.7))))
    if "auto_image" in form:
        updates.append("auto_image = ?")
        values.append(1 if form["auto_image"] else 0)
    if updates:
        values.append(drawer_id)
        conn.execute(f"UPDATE drawers SET {', '.join(updates)} WHERE id = ?", values)
        conn.commit()
    return {"ok": True}


@app.get("/api/agents")
def list_agents(request: Request):
    user = security.require_user(request)
    rows = db().execute(
        "SELECT id, name, role, persona, model, active FROM agents"
        " WHERE user_id = ? ORDER BY id", (user["id"],),
    ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/agents")
async def create_agent(request: Request):
    """Création manuelle d'agents maître / sous-agents par l'utilisateur."""
    user = security.require_user(request)
    form = await request.json()
    cur = db().execute(
        "INSERT INTO agents(user_id, name, role, persona, model, drawer_id)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (user["id"], form.get("name", "Agent"), form.get("role", "worker"),
         form.get("persona", ""), form.get("model") or None,
         form.get("drawer_id")),
    )
    db().commit()
    return {"ok": True, "id": cur.lastrowid}


@app.delete("/api/agents/{agent_id}")
async def delete_agent(agent_id: int, request: Request):
    user = security.require_user(request)
    conn = db()
    row = conn.execute("SELECT user_id FROM agents WHERE id = ?", (agent_id,)).fetchone()
    if not row or row["user_id"] != user["id"]:
        raise HTTPException(404, "Agent introuvable")
    conn.execute("DELETE FROM agents WHERE id = ?", (agent_id,))
    conn.commit()
    return {"ok": True}


@app.post("/api/agents/ai-propose")
async def ai_propose_agents(request: Request):
    """L'IA propose et crée une escadrille d'agents selon le besoin."""
    user = security.require_user(request)
    form = await request.json()
    created = await agents.propose_agents(user["id"], form.get("need", ""))
    if not created:
        raise HTTPException(502, "L'IA n'a pas pu proposer d'agents, réessaie")
    return {"ok": True, "agents": created}


@app.post("/api/knowledge/seed")
async def knowledge_seed(request: Request):
    """Base de « conscience humaine » : un tiroir que l'IA remplit et classe elle-même."""
    user = security.require_user(request)
    conn = db()
    row = conn.execute("SELECT id FROM drawers WHERE user_id = ? AND name LIKE ?",
                       (user["id"], "%Conscience humaine%")).fetchone()
    if row:
        return {"ok": True, "drawer_id": row["id"], "existing": True}
    cur = conn.execute(
        "INSERT INTO drawers(user_id, name, description, persona) VALUES (?, ?, ?, ?)",
        (user["id"], "Conscience humaine",
         "Base de connaissance humaine cataloguée par l'IA : arts, sciences, philosophie, "
         "technique, marketing… L'IA la développe elle-même, thème par thème.",
         "Tu es le bibliothécaire de la connaissance humaine : exhaustif, classé, précis."),
    )
    conn.commit()
    return {"ok": True, "drawer_id": cur.lastrowid, "existing": False}


@app.post("/api/knowledge/{drawer_id}/theme")
async def knowledge_theme(drawer_id: int, request: Request):
    """L'IA catalogue un thème dans le tiroir de connaissance (auto-développement)."""
    user = security.require_user(request)
    form = await request.json()
    theme = (form.get("theme") or "").strip()
    if not theme:
        raise HTTPException(400, "Thème vide")
    conn = db()
    row = conn.execute("SELECT * FROM drawers WHERE id = ? AND user_id = ?",
                       (drawer_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404, "Tiroir introuvable")
    try:
        existing_lessons = json.loads(row["lessons_json"] or "[]")
    except ValueError:
        existing_lessons = []
    raw = await dispatcher.chat([
        {"role": "system", "content": "Tu catalogues un thème de la connaissance humaine "
         "dans une mémoire structurée. Réponds en 5 à 8 points factuels (une ligne chacun), "
         "commencant par '- ', couvrant l'essentiel du thème."},
        {"role": "user", "content": f"Thème : {theme}"},
    ], max_tokens=500, user_id=user["id"])
    conn.execute(
        "INSERT INTO messages(drawer_id, role, content, kind, meta_json)"
        " VALUES (?, 'assistant', ?, 'knowledge', ?)",
        (drawer_id, raw, json.dumps({"theme": theme}, ensure_ascii=False)),
    )
    new_lessons = [l[2:].strip() for l in raw.splitlines() if l.strip().startswith("-")]
    merged = list(dict.fromkeys(existing_lessons + new_lessons))[-40:]
    conn.execute("UPDATE drawers SET lessons_json = ? WHERE id = ?",
                 (json.dumps(merged, ensure_ascii=False), drawer_id))
    conn.execute(
        "INSERT INTO evolution_log(user_id, drawer_id, kind, content, status)"
        " VALUES (?, ?, 'knowledge', ?, 'applied')",
        (user["id"], drawer_id, f"Thème catalogué : {theme}"),
    )
    conn.commit()
    return {"ok": True, "points": new_lessons}


@app.post("/api/drawers/{drawer_id}/blocks/{block_id}/apply")
async def apply_block_in_chat(drawer_id: int, block_id: int, request: Request):
    """Blocs à la volée : l'IA remplit les variables avec le contexte du tiroir
    et insère le résultat dans la conversation."""
    user = security.require_user(request)
    form = await request.json()
    row = db().execute("SELECT template FROM blocks WHERE id = ? AND user_id = ?",
                       (block_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404, "Bloc introuvable")
    brief = form.get("brief", "")
    rendered = blocks.fill_and_save(user["id"], block_id, {})
    try:
        variables = blocks.extract_variables(row["template"])
        if variables:
            filled = await dispatcher.chat([
                {"role": "system", "content": "Tu remplis les variables d'un template validé."
                 " Réponds UNIQUEMENT en JSON : {\"var\": \"valeur\", ...}"},
                {"role": "user", "content": f"Variables : {variables}\nContexte du tiroir : "
                 f"{brief}\nTemplate :\n{row['template'][:1500]}"},
            ], max_tokens=900, user_id=user["id"])
            s, e = filled.find("{"), filled.rfind("}")
            values = json.loads(filled[s:e + 1]) if s >= 0 else {}
            rendered = blocks.fill_and_save(user["id"], block_id, values)
    except Exception:  # noqa: BLE001
        pass
    conn = db()
    conn.execute(
        "INSERT INTO messages(drawer_id, role, content, kind, meta_json)"
        " VALUES (?, 'assistant', ?, 'block', ?)",
        (drawer_id, rendered, json.dumps({"block_id": block_id}, ensure_ascii=False)),
    )
    conn.commit()
    return {"ok": True, "rendered": rendered}


@app.post("/api/drawers/{drawer_id}/improve")
async def propose_improvements(drawer_id: int, request: Request):
    """Boucle d'amélioration : l'IA critique ses propres réglages et propose mieux."""
    user = security.require_user(request)
    conn = db()
    row = conn.execute("SELECT * FROM drawers WHERE id = ? AND user_id = ?",
                       (drawer_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404, "Tiroir introuvable")
    try:
        lessons = json.loads(row["lessons_json"] or "[]")
    except ValueError:
        lessons = []
    raw = await dispatcher.chat([
        {"role": "system", "content": "Tu auto-évalues ton assistant sur ce tiroir. "
         'Réponds UNIQUEMENT en JSON : {"proposals": ["amélioration concrète 1", ...]}'
         " — 3 propositions max, actionnables (persona, style, méthode, bloc)."},
        {"role": "user", "content": f"Persona : {row['persona'] or '—'}\n"
         f"Leçons actuelles : {lessons}\nRésumé : {row['summary'] or '—'}"},
    ], max_tokens=400, user_id=user["id"])
    try:
        s, e = raw.find("{"), raw.rfind("}")
        proposals = json.loads(raw[s:e + 1]).get("proposals", [])
    except (ValueError, TypeError):
        raise HTTPException(502, "Propositions illisibles, réessaie")
    ids = []
    for p in proposals[:5]:
        cur = conn.execute(
            "INSERT INTO evolution_log(user_id, drawer_id, kind, content, status)"
            " VALUES (?, ?, 'proposal', ?, 'proposed')", (user["id"], drawer_id, str(p)),
        )
        ids.append(cur.lastrowid)
    conn.commit()
    return {"ok": True, "proposals": proposals, "ids": ids}


@app.post("/api/evolution/{log_id}/apply")
async def apply_improvement(log_id: int, request: Request):
    """Validation utilisateur : la proposition devient une leçon du tiroir."""
    user = security.require_user(request)
    conn = db()
    row = conn.execute("SELECT * FROM evolution_log WHERE id = ? AND user_id = ?",
                       (log_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404, "Introuvable")
    drawer = conn.execute("SELECT lessons_json FROM drawers WHERE id = ?",
                          (row["drawer_id"],)).fetchone()
    try:
        lessons = json.loads(drawer["lessons_json"] or "[]") if drawer else []
    except ValueError:
        lessons = []
    lessons = list(dict.fromkeys(lessons + [row["content"]]))[-20:]
    if drawer:
        conn.execute("UPDATE drawers SET lessons_json = ? WHERE id = ?",
                     (json.dumps(lessons, ensure_ascii=False), row["drawer_id"]))
    conn.execute("UPDATE evolution_log SET status = 'applied' WHERE id = ?", (log_id,))
    conn.commit()
    return {"ok": True, "lessons": lessons}


@app.get("/api/drawers/{drawer_id}/memory")
def drawer_memory(drawer_id: int, request: Request):
    user = security.require_user(request)
    row = db().execute("SELECT summary, lessons_json FROM drawers WHERE id = ? AND user_id = ?",
                       (drawer_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404)
    try:
        lessons = json.loads(row["lessons_json"] or "[]")
    except ValueError:
        lessons = []
    return {"summary": row["summary"], "lessons": lessons}


# =====================================================================
#  Images (mono + bulk + re-prompt)
# =====================================================================

@app.post("/api/images/generate")
async def generate_image(request: Request):
    user = security.require_user(request)
    form = await request.json()
    prompt = (form.get("prompt") or "").strip()
    style = form.get("style")
    size = form.get("size", "1024x1024")
    if not prompt:
        raise HTTPException(400, "Prompt vide")
    conn = db()
    style_prompt = None
    if style:
        row = conn.execute("SELECT prompt FROM image_styles WHERE slug = ?", (style,)).fetchone()
        style_prompt = row["prompt"] if row else None
    final_prompt = bulk.build_prompt(prompt, style_prompt)
    data, model = await dispatcher.image(final_prompt, size, user_id=user["id"])
    path = bulk.save_image_bytes(data)
    conn.execute(
        "INSERT INTO images(job_id, user_id, prompt, style_slug, model, file_path)"
        " VALUES (NULL, ?, ?, ?, ?, ?)",
        (user["id"], prompt, style, model, path),
    )
    conn.commit()
    return {"ok": True, "url": "/" + path, "prompt": prompt, "style": style,
            "final_prompt": final_prompt, "model": model}


@app.post("/api/images/bulk")
async def bulk_images(request: Request):
    user = security.require_user(request)
    form = await request.json()
    prompt = (form.get("prompt") or "").strip()
    total = min(int(form.get("total", 10)), config.get_int_setting(db(), "bulk_max_jobs", 400))
    if not prompt or total < 1:
        raise HTTPException(400, "Prompt et total requis")
    cur = db().execute(
        "INSERT INTO image_jobs(user_id, prompt, style_slug, size, total, status)"
        " VALUES (?, ?, ?, ?, ?, 'pending')",
        (user["id"], prompt, form.get("style"), form.get("size", "1024x1024"), total),
    )
    db().commit()
    bulk.start_job(cur.lastrowid)
    return {"ok": True, "job_id": cur.lastrowid}


@app.get("/api/images/jobs")
def list_jobs(request: Request):
    user = security.require_user(request)
    rows = db().execute(
        "SELECT * FROM image_jobs WHERE user_id = ? ORDER BY id DESC LIMIT 50",
        (user["id"],),
    ).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/images/gallery")
def gallery(request: Request, page: int = 0, per_page: int = 24):
    user = security.require_user(request)
    conn = db()
    total = conn.execute("SELECT COUNT(*) FROM images WHERE user_id = ?",
                         (user["id"],)).fetchone()[0]
    rows = conn.execute(
        "SELECT id, prompt, style_slug, model, file_path, created_at FROM images"
        " WHERE user_id = ? ORDER BY id DESC LIMIT ? OFFSET ?",
        (user["id"], per_page, page * per_page),
    ).fetchall()
    return {"total": total, "pages": (total + per_page - 1) // per_page,
            "page": page, "items": [dict(r) for r in rows]}


@app.post("/api/images/{image_id}/regenerate")
async def regenerate(image_id: int, request: Request):
    """Re-questionnable : on reprend le prompt, on le change, on refait l'image."""
    user = security.require_user(request)
    form = await request.json()
    new_prompt = (form.get("prompt") or "").strip()
    row = db().execute("SELECT * FROM images WHERE id = ? AND user_id = ?",
                       (image_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404)
    prompt = new_prompt or row["prompt"]
    conn = db()
    style_prompt = None
    if row["style_slug"]:
        srow = conn.execute("SELECT prompt FROM image_styles WHERE slug = ?",
                            (row["style_slug"],)).fetchone()
        style_prompt = srow["prompt"] if srow else None
    data, model = await dispatcher.image(bulk.build_prompt(prompt, style_prompt),
                                         "1024x1024", user_id=user["id"])
    path = bulk.save_image_bytes(data)
    conn.execute(
        "INSERT INTO images(job_id, user_id, prompt, style_slug, model, file_path)"
        " VALUES (NULL, ?, ?, ?, ?, ?)", (user["id"], prompt, row["style_slug"], model, path),
    )
    conn.commit()
    return {"ok": True, "url": "/" + path}


# =====================================================================
#  Blocs
# =====================================================================

@app.get("/api/blocks")
def list_blocks(request: Request):
    user = security.require_user(request)
    rows = db().execute(
        "SELECT id, name, lang, variables_json, version, created_at FROM blocks"
        " WHERE user_id = ? ORDER BY id DESC", (user["id"],),
    ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/blocks")
async def create_block(request: Request):
    user = security.require_user(request)
    form = await request.json()
    result = blocks.create(user["id"], form.get("name", "Bloc"),
                           form.get("lang", "html"), form.get("template", ""))
    return {"ok": True, **result}


@app.get("/api/blocks/{block_id}/preview")
def preview_block(block_id: int, request: Request):
    user = security.require_user(request)
    row = db().execute("SELECT template FROM blocks WHERE id = ? AND user_id = ?",
                       (block_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404)
    return blocks.validate(row["template"])


@app.post("/api/blocks/{block_id}/render")
async def render_block(block_id: int, request: Request):
    user = security.require_user(request)
    form = await request.json()
    try:
        rendered = blocks.fill_and_save(user["id"], block_id, form.get("values", {}))
    except ValueError as exc:
        raise HTTPException(404, str(exc))
    return {"ok": True, "rendered": rendered}


@app.post("/api/blocks/{block_id}/ai-fill")
async def ai_fill(block_id: int, request: Request):
    """L'IA remplit uniquement les variables du bloc."""
    user = security.require_user(request)
    form = await request.json()
    brief = form.get("brief", "")
    row = db().execute("SELECT template, variables_json FROM blocks WHERE id = ? AND user_id = ?",
                       (block_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(404)
    try:
        variables = json.loads(row["variables_json"] or "[]")
    except ValueError:
        variables = blocks.extract_variables(row["template"])
    raw = await dispatcher.chat([
        {"role": "system", "content": "Tu remplis les variables d'un template validé."
         " Réponds UNIQUEMENT en JSON : {\"var\": \"valeur\", ...}"},
        {"role": "user", "content": f"Variables : {variables}\nBrief : {brief}"},
    ], max_tokens=800, user_id=user["id"])
    try:
        s, e = raw.find("{"), raw.rfind("}")
        values = json.loads(raw[s:e + 1])
    except (ValueError, TypeError):
        values = {}
    rendered = blocks.fill_and_save(user["id"], block_id, values)
    return {"ok": True, "rendered": rendered, "values": values}


# =====================================================================
#  Admin, clés, stats, presets, paramètres
# =====================================================================

@app.get("/api/keys")
def list_keys(request: Request):
    security.require_admin(request)
    return key_stats_snapshot()


# ----- Mes clés API (chaque utilisateur, sans limite de quantité) -----

@app.get("/api/my/keys")
def my_keys(request: Request):
    user = security.require_user(request)
    return key_stats_snapshot(user_id=user["id"])


@app.post("/api/my/keys")
async def add_my_keys(request: Request):
    """Champ texte multi-lignes : une clé par ligne, autant que voulu."""
    user = security.require_user(request)
    form = await request.json()
    added = _insert_user_keys(user["id"], form.get("keys"))
    if added == 0:
        raise HTTPException(400, "Aucune clé valide trouvée (une par ligne, 20+ caractères)")
    return {"ok": True, "added": added}


@app.delete("/api/my/keys/{key_id}")
async def delete_my_key(key_id: int, request: Request):
    user = security.require_user(request)
    conn = db()
    row = conn.execute("SELECT user_id FROM api_keys WHERE id = ?", (key_id,)).fetchone()
    if not row or row["user_id"] != user["id"]:
        raise HTTPException(404, "Clé introuvable")
    conn.execute("DELETE FROM key_stats WHERE key_id = ?", (key_id,))
    conn.execute("DELETE FROM api_keys WHERE id = ?", (key_id,))
    conn.commit()
    asyncio.ensure_future(dispatcher.refresh_keys())
    return {"ok": True}


@app.post("/api/keys")
async def add_key(request: Request):
    """Clés SHARED ajoutées par l'Admin (user_id NULL) : disponibles pour tous."""
    security.require_admin(request)
    form = await request.json()
    conn = db()
    count = conn.execute("SELECT COUNT(*) FROM api_keys").fetchone()[0]
    key = (form.get("api_key") or "").strip()
    if len(key) < 20:
        raise HTTPException(400, "Clé invalide")
    try:
        conn.execute("INSERT INTO api_keys(user_id, label, api_key) VALUES (NULL, ?, ?)",
                     (form.get("label", f"Clé partagée {count + 1}"), key))
        conn.commit()
    except Exception:  # noqa: BLE001
        raise HTTPException(400, "Clé déjà enregistrée")
    asyncio.ensure_future(dispatcher.refresh_keys())
    return {"ok": True}


@app.post("/api/keys/{key_id}/toggle")
async def toggle_key(key_id: int, request: Request):
    security.require_admin(request)
    db().execute("UPDATE api_keys SET active = 1 - active WHERE id = ?", (key_id,))
    db().commit()
    asyncio.ensure_future(dispatcher.refresh_keys())
    return {"ok": True}


@app.delete("/api/keys/{key_id}")
async def delete_key(key_id: int, request: Request):
    security.require_admin(request)
    db().execute("DELETE FROM key_stats WHERE key_id = ?", (key_id,))
    db().execute("DELETE FROM api_keys WHERE id = ?", (key_id,))
    db().commit()
    asyncio.ensure_future(dispatcher.refresh_keys())
    return {"ok": True}


@app.get("/api/stats")
def stats(request: Request):
    user = security.require_user(request)
    conn = db()
    totals = dict(conn.execute(
        "SELECT COUNT(*) AS req, SUM(ok) AS ok, AVG(latency_ms) AS latency,"
        " SUM(tokens) AS tokens FROM request_log").fetchone())
    daily = conn.execute(
        "SELECT date(created_at) AS day, COUNT(*) AS n, SUM(ok) AS ok,"
        " SUM(tokens) AS tokens FROM request_log"
        " GROUP BY date(created_at) ORDER BY day DESC LIMIT 14").fetchall()
    images_count = conn.execute("SELECT COUNT(*) FROM images").fetchone()[0]
    by_model = conn.execute(
        "SELECT model, COUNT(*) AS n FROM request_log GROUP BY model ORDER BY n DESC LIMIT 10"
    ).fetchall()
    return {"totals": totals, "daily": [dict(r) for r in daily],
            "images": images_count, "by_model": [dict(r) for r in by_model],
            "keys": key_stats_snapshot(user_id=user["id"])}


@app.get("/api/presets")
def presets(request: Request, category: str | None = None):
    security.require_user(request)
    if category:
        rows = db().execute("SELECT * FROM presets WHERE category = ? ORDER BY id",
                            (category,)).fetchall()
    else:
        rows = db().execute("SELECT * FROM presets ORDER BY category, id").fetchall()
    return [dict(r) for r in rows]


@app.get("/api/settings")
def get_settings(request: Request):
    security.require_admin(request)
    rows = db().execute("SELECT key, value FROM settings ORDER BY key").fetchall()
    return [dict(r) for r in rows]


@app.post("/api/settings")
async def set_settings(request: Request):
    security.require_admin(request)
    form = await request.json()
    conn = db()
    for k, v in form.items():
        if k in config.DEFAULT_SETTINGS:
            conn.execute("INSERT INTO settings(key, value) VALUES (?, ?)"
                         " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                         (k, str(v)))
    conn.commit()
    return {"ok": True}


@app.get("/api/evolution")
def evolution(request: Request):
    user = security.require_user(request)
    rows = db().execute(
        "SELECT id, drawer_id, kind, content, status, created_at FROM evolution_log"
        " WHERE user_id = ? ORDER BY id DESC LIMIT 100", (user["id"],)).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/users")
def users(request: Request):
    security.require_admin(request)
    rows = db().execute(
        "SELECT id, username, email, role, onboarding_done, created_at FROM users"
        " ORDER BY id").fetchall()
    return [dict(r) for r in rows]


@app.get("/health")
def health():
    return {"ok": True, "app": "VOANH 2027"}
