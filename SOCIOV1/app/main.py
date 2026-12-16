from __future__ import annotations

import asyncio
import json

import uvicorn
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import agents, config, engine
from .db import db, log_event
from .dispatcher import dispatcher

app = FastAPI(title="SOCIOV1")
templates = Jinja2Templates(directory=str(config.BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(config.BASE_DIR / "static")), name="static")


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    camps = db().execute(
        "SELECT c.*, (SELECT COUNT(*) FROM texts t WHERE t.campaign_id = c.id"
        " AND t.status IN ('validated','forced')) AS done FROM campaigns c"
        " ORDER BY c.id DESC LIMIT 50").fetchall()
    return templates.TemplateResponse(request, "index.html",
                                      {"campaigns": camps, "target": config.DEFAULT_TARGET})


@app.post("/campaign/new")
async def new_campaign(subject: str = Form(...), target: int = Form(config.DEFAULT_TARGET)):
    target = max(10, min(400, target or config.DEFAULT_TARGET))
    conn = db()
    cur = conn.execute("INSERT INTO campaigns(subject, target, words) VALUES (?, ?, ?)",
                       (subject.strip(), target, config.DEFAULT_WORDS))
    conn.commit()
    campaign_id = cur.lastrowid
    log_event(campaign_id, "DISPATCHEUR",
                 f"Nouvelle campagne : « {subject.strip()} » — {target} textes")
    engine.start(campaign_id)
    return RedirectResponse(f"/campaign/{campaign_id}", status_code=303)


@app.post("/campaign/{campaign_id}/cancel")
async def cancel_campaign(campaign_id: int):
    db().execute("UPDATE campaigns SET status = 'cancelled' WHERE id = ?", (campaign_id,))
    db().commit()
    engine.cancel(campaign_id)
    return RedirectResponse(f"/campaign/{campaign_id}", status_code=303)


@app.get("/campaign/{campaign_id}", response_class=HTMLResponse)
async def campaign_page(request: Request, campaign_id: int):
    camp = db().execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    if not camp:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request, "campaign.html", {"camp": camp})


@app.get("/api/campaign/{campaign_id}/state")
async def campaign_state(campaign_id: int):
    conn = db()
    camp = conn.execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    if not camp:
        return JSONResponse({"error": "not found"}, status_code=404)
    counts = conn.execute(
        "SELECT status, COUNT(*) AS c FROM texts WHERE campaign_id = ? GROUP BY status",
        (campaign_id,)).fetchall()
    by_status = {r["status"]: r["c"] for r in counts}
    done = by_status.get("validated", 0) + by_status.get("forced", 0)
    texts = conn.execute(
        "SELECT id, n, title, worker, status, score, attempts, substr(content, -160) AS tail"
        " FROM texts WHERE campaign_id = ? AND status IN ('validated','forced')"
        " ORDER BY n DESC LIMIT 12", (campaign_id,)).fetchall()
    events = conn.execute(
        "SELECT ts, agent, level, message FROM events WHERE campaign_id = ?"
        " ORDER BY id DESC LIMIT 60", (campaign_id,)).fetchall()
    variables = conn.execute(
        "SELECT name, value, updated_by FROM variables WHERE campaign_id = ? ORDER BY name",
        (campaign_id,)).fetchall()
    workers = []
    for i in range(10):
        row = conn.execute(
            "SELECT n, title FROM texts WHERE campaign_id = ? AND worker = ?"
            " AND status = 'writing' ORDER BY n LIMIT 1",
            (campaign_id, agents.worker_name(i))).fetchone()
        workers.append({"name": agents.worker_name(i), "current": dict(row) if row else None})
    try:
        rpms = await dispatcher.rpm_view()
    except Exception:  # noqa: BLE001
        rpms = []
    return {
        "campaign": {"id": camp["id"], "subject": camp["subject"], "target": camp["target"],
                     "status": camp["status"], "phase": camp["phase"],
                     "synthesis": camp["synthesis"]},
        "counts": {"done": done, "writing": by_status.get("writing", 0),
                   "pending": by_status.get("pending", 0), "total": camp["target"]},
        "workers": workers, "texts": [dict(t) for t in texts],
        "events": [dict(e) for e in events], "variables": [dict(v) for v in variables],
        "rpm": rpms,
    }


@app.get("/api/campaign/{campaign_id}/text/{n}")
async def get_text(campaign_id: int, n: int):
    row = db().execute(
        "SELECT n, title, worker, status, score, note, content FROM texts"
        " WHERE campaign_id = ? AND n = ?", (campaign_id, n)).fetchone()
    if not row:
        return JSONResponse({"error": "not found"}, status_code=404)
    return dict(row)


@app.get("/keys", response_class=HTMLResponse)
async def keys_page(request: Request):
    keys = db().execute(
        "SELECT k.*, COALESCE(s.requests_ok, 0) AS ok, COALESCE(s.requests_fail, 0) AS fails"
        " FROM api_keys k LEFT JOIN key_stats s ON s.key_id = k.id ORDER BY k.id").fetchall()
    return templates.TemplateResponse(request, "keys.html", {"keys": keys})


@app.post("/keys/add")
async def keys_add(api_key: str = Form(...), label: str = Form(""),
                   rpm_limit: int = Form(config.DEFAULT_RPM_PER_KEY)):
    db().execute("INSERT INTO api_keys(api_key, label, rpm_limit) VALUES (?, ?, ?)",
                 (api_key.strip(), label.strip(), max(1, rpm_limit)))
    db().commit()
    return RedirectResponse("/keys", status_code=303)


@app.post("/keys/{key_id}/toggle")
async def keys_toggle(key_id: int):
    db().execute("UPDATE api_keys SET active = 1 - active WHERE id = ?", (key_id,))
    db().commit()
    return RedirectResponse("/keys", status_code=303)


@app.post("/keys/{key_id}/delete")
async def keys_delete(key_id: int):
    db().execute("DELETE FROM api_keys WHERE id = ?", (key_id,))
    db().execute("DELETE FROM key_stats WHERE key_id = ?", (key_id,))
    db().commit()
    return RedirectResponse("/keys", status_code=303)


@app.get("/research/{campaign_id}", response_class=HTMLResponse)
async def research_page(request: Request, campaign_id: int, q: str = ""):
    camp = db().execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    if not camp:
        return RedirectResponse("/", status_code=303)
    if q:
        rows = db().execute(
            "SELECT id, n, title, worker, score, status FROM texts WHERE campaign_id = ?"
            " AND content LIKE ? ORDER BY n", (campaign_id, f"%{q}%")).fetchall()
    else:
        rows = db().execute(
            "SELECT id, n, title, worker, score, status FROM texts WHERE campaign_id = ?"
            " AND status IN ('validated','forced') ORDER BY n", (campaign_id,)).fetchall()
    return templates.TemplateResponse(request, "research.html",
                                      {"camp": camp, "texts": rows, "q": q})


@app.get("/export/{campaign_id}.md", response_class=PlainTextResponse)
async def export_md(campaign_id: int):
    camp = db().execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    if not camp:
        return PlainTextResponse("introuvable", status_code=404)
    lines = [f"# SOCIOV1 — {camp['subject']}", "",
             f"Recherche de {camp['target']} textes — centre SOCIOV1",
             "Changement climatique, justice environnementale, actions urgentes.", ""]
    if camp["synthesis"]:
        lines += ["## Synthèse finale", "", camp["synthesis"], ""]
    lines.append("## Sommaire")
    for r in db().execute("SELECT n, title FROM outline WHERE campaign_id = ? ORDER BY n",
                          (campaign_id,)).fetchall():
        lines.append(f"{r['n']}. {r['title']}")
    for r in db().execute(
            "SELECT n, title, worker, score, content FROM texts WHERE campaign_id = ?"
            " AND status IN ('validated','forced') ORDER BY n", (campaign_id,)).fetchall():
        lines += ["", f"---", "", f"## {r['n']}. {r['title']}",
                  f"*{r['worker']} — score {r['score']}/10*", "", r["content"]]
    return "\n".join(lines)


@app.get("/export/{campaign_id}.html")
async def export_html(campaign_id: int):
    camp = db().execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    if not camp:
        return PlainTextResponse("introuvable", status_code=404)
    parts = [f"<h1>SOCIOV1 — {camp['subject']}</h1>"]
    if camp["synthesis"]:
        parts.append(f"<h2>Synthèse finale</h2><p>{camp['synthesis']}</p>")
    for r in db().execute(
            "SELECT n, title, worker, score, content FROM texts WHERE campaign_id = ?"
            " AND status IN ('validated','forced') ORDER BY n", (campaign_id,)).fetchall():
        parts.append(f"<article><h2>{r['n']}. {r['title']}</h2>"
                     f"<p class=meta>{r['worker']} — score {r['score']}/10</p>"
                     f"<p>{r['content']}</p></article>")
    style = ("body{font-family:Georgia,serif;max-width:820px;margin:2rem auto;"
             "line-height:1.6;color:#111}h1,h2{color:#0a6e6e}.meta{color:#666;"
             "font-style:italic}article{border-top:1px solid #ccc;padding-top:1rem}")
    html = (f"<!doctype html><html lang=fr><head><meta charset=utf-8>"
            f"<title>SOCIOV1 — {camp['subject']}</title><style>{style}</style></head>"
            f"<body>{''.join(parts)}</body></html>")
    return HTMLResponse(html)


def main() -> None:
    uvicorn.run(app, host="127.0.0.1", port=8601, log_level="info")


if __name__ == "__main__":
    main()
