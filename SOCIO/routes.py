"""SOCIO — sous-application FastAPI montée sur /socio.

Pages + API JSON + flux SSE temps réel (agents, textes, images, variables).
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import security
from app.db import db, init_db
from app.dispatcher import key_stats_snapshot
from . import engine
from . import keys as keys_mod
from .keys import governor

SOCIO = Path(__file__).resolve().parent

socio_app = FastAPI(title="VOANH SOCIO — Centre de recherche")
templates = Jinja2Templates(directory=str(SOCIO / "templates"))
socio_app.mount("/static", StaticFiles(directory=str(SOCIO / "static")),
                name="socio_static")


@socio_app.on_event("startup")
def startup() -> None:
    init_db()
    engine.init_db()


@socio_app.middleware("http")
async def _ensure_tables(request, call_next):
    engine.ensure_db()
    return await call_next(request)


def _user(request: Request) -> dict:
    return security.require_user(request)


# ---------------------------------------------------------------- page

@socio_app.get("/", response_class=HTMLResponse)
def center(request: Request):
    user = security.current_user(request)
    if not user:
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse(request, "center.html", {"request": request,
                                                               "user": user})


# ---------------------------------------------------------------- missions

@socio_app.post("/api/missions")
async def create_mission(request: Request):
    user = _user(request)
    form = await request.json()
    subject = (form.get("subject") or "").strip()
    if len(subject) < 5:
        raise HTTPException(400, "Sujet trop court : soyez précis.")
    total = max(20, min(int(form.get("total") or 200), 400))
    with_images = 1 if form.get("with_images", True) else 0
    conn = db()
    cur = conn.execute(
        "INSERT INTO socio_missions(user_id, subject, total, with_images)"
        " VALUES (?, ?, ?, ?)",
        (user["id"], subject, total, with_images))
    conn.commit()
    mid = cur.lastrowid
    engine.set_agent(mid, "CENTRE SOCIO", "pending", "en attente de lancement")
    engine.start_mission(mid)
    return {"ok": True, "mission_id": mid}


@socio_app.get("/api/missions")
def list_missions(request: Request):
    user = _user(request)
    rows = db().execute(
        "SELECT id, subject, total, phase, status, created_at FROM socio_missions"
        " WHERE user_id=? ORDER BY id DESC LIMIT 20", (user["id"],)).fetchall()
    return [dict(r) for r in rows]


@socio_app.get("/api/missions/{mid}/stats")
def mission_stats(mid: int, request: Request):
    user = _user(request)
    _own(mid, user["id"])
    stats = engine.mission_stats(mid)
    stats["agents"] = engine.AGENT_STATE.get(mid, {})
    stats["keys"] = governor.snapshot()
    stats["keys_detail"] = key_stats_snapshot(user["id"])
    return stats


@socio_app.post("/api/missions/{mid}/cancel")
async def cancel(mid: int, request: Request):
    user = _user(request)
    _own(mid, user["id"])
    engine.cancel_mission(mid)
    return {"ok": True}


@socio_app.post("/api/missions/{mid}/directive")
async def directive(mid: int, request: Request):
    user = _user(request)
    _own(mid, user["id"])
    form = await request.json()
    text = (form.get("directive") or "").strip()
    if len(text) < 3:
        raise HTTPException(400, "Directive vide")
    mission = db().execute("SELECT status FROM socio_missions WHERE id=?",
                           (mid,)).fetchone()
    if not mission or mission["status"] != "running":
        raise HTTPException(400, "La mission ne tourne plus : directive ignorée.")
    await engine.reprogram(mid, text)
    return {"ok": True}


def _own(mid: int, user_id: int) -> None:
    row = db().execute("SELECT user_id FROM socio_missions WHERE id=?",
                       (mid,)).fetchone()
    if not row or row["user_id"] != user_id:
        raise HTTPException(404, "Mission introuvable")


# ---------------------------------------------------------------- données live

@socio_app.get("/api/missions/{mid}/texts")
def texts(mid: int, request: Request, since_id: int = 0, limit: int = 50):
    user = _user(request)
    _own(mid, user["id"])
    rows = db().execute(
        "SELECT id, n, title, content, score, repaired, status, persona, axis, angle"
        " FROM socio_texts WHERE mission_id=? AND id>? ORDER BY id LIMIT ?",
        (mid, since_id, max(1, min(limit, 100)))).fetchall()
    return [dict(r) for r in rows]


@socio_app.get("/api/missions/{mid}/export")
def export(mid: int, request: Request):
    user = _user(request)
    _own(mid, user["id"])
    mission = db().execute("SELECT * FROM socio_missions WHERE id=?", (mid,)).fetchone()
    rows = db().execute(
        "SELECT n, title, content, persona, axis, score FROM socio_texts"
        " WHERE mission_id=? AND status='done' ORDER BY n", (mid,)).fetchall()
    parts = [
        f"# SOCIO — Corpus de recherche\n\nSujet : {mission['subject']}\n",
        f"Textes : {len(rows)} · Rapport de cohérence : {mission['report']}\n",
    ]
    for r in rows:
        parts.append(f"\n---\n\n## #{r['n']} · {r['title']}\n\n"
                     f"*Axe : {r['axis']} — Persona : {r['persona']} — Score : {r['score']}/10*\n\n"
                     f"{r['content']}\n")
    from fastapi.responses import Response
    return Response("\n".join(parts), media_type="text/markdown",
                    headers={"Content-Disposition":
                             f"attachment; filename=socio_mission_{mid}.md"})


# ---------------------------------------------------------------- clés (RPM)

@socio_app.get("/api/keys")
def list_keys(request: Request):
    user = _user(request)
    rpms = keys_mod.get_rpms()
    out = []
    for k in key_stats_snapshot(user["id"]):
        k["rpm"] = rpms.get(k["id"], keys_mod.DEFAULT_RPM)
        out.append(k)
    return out


@socio_app.post("/api/keys/{key_id}/rpm")
async def set_key_rpm(key_id: int, request: Request):
    user = _user(request)
    form = await request.json()
    rpm = int(form.get("rpm") or keys_mod.DEFAULT_RPM)
    keys_mod.set_rpm(key_id, rpm)
    return {"ok": True, "key_id": key_id, "rpm": rpm}


# ---------------------------------------------------------------- SSE

@socio_app.get("/api/missions/{mid}/stream")
async def stream(mid: int, request: Request):
    user = _user(request)
    _own(mid, user["id"])

    async def gen():
        last_event = 0
        last_stats = -1
        idle_polls = 0
        while True:
            rows = db().execute(
                "SELECT id, kind, agent, message, payload_json FROM socio_events"
                " WHERE mission_id=? AND id>? ORDER BY id LIMIT 40",
                (mid, last_event)).fetchall()
            if rows:
                idle_polls = 0
                for r in rows:
                    last_event = r["id"]
                    data = json.dumps({
                        "kind": r["kind"], "agent": r["agent"],
                        "message": r["message"],
                        "payload": json.loads(r["payload_json"] or "{}"),
                    }, ensure_ascii=False)
                    yield f"id: {r['id']}\nevent: {r['kind']}\ndata: {data}\n\n"
            else:
                idle_polls += 1

            stats = engine.mission_stats(mid)
            sig = (stats["phase"], stats["done"], stats["failed"],
                   stats["status"], stats["avg_score"])
            if sig != last_stats:
                last_stats = sig
                stats["agents"] = engine.AGENT_STATE.get(mid, {})
                stats["keys"] = governor.snapshot()
                yield f"event: stats\ndata: {json.dumps(stats, ensure_ascii=False)}\n\n"

            if idle_polls >= 4 and stats["status"] in ("done", "error", "cancelled"):
                yield "event: close\ndata: {}\n\n"
                return
            await asyncio.sleep(0.9)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})
