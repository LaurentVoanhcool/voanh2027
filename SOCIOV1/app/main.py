from __future__ import annotations

import json

import uvicorn
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import agents, config, engine, images, revue
from .db import db, log_event
from .dispatcher import dispatcher

app = FastAPI(title="SOCIOV1 V2")
templates = Jinja2Templates(directory=str(config.BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(config.BASE_DIR / "static")), name="static")
app.mount("/media", StaticFiles(directory=str(config.MEDIA_DIR)), name="media")


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    camps = db().execute(
        "SELECT c.*, (SELECT COUNT(*) FROM texts t WHERE t.campaign_id = c.id"
        " AND t.status IN ('validated','flagged_review')) AS done FROM campaigns c"
        " ORDER BY c.id DESC LIMIT 50").fetchall()
    domains = config.DOMAINS
    return templates.TemplateResponse(request, "index.html",
                                      {"campaigns": camps, "domains": domains,
                                       "target": config.DEFAULT_TARGET})


@app.post("/campaign/new")
async def new_campaign(question: str = Form(...),
                       target: int = Form(config.DEFAULT_TARGET),
                       fact_check: str = Form("")):
    target = max(10, min(400, target or config.DEFAULT_TARGET))
    options = {"fact_check": bool(fact_check)}
    conn = db()
    cur = conn.execute(
        "INSERT INTO campaigns(question, target, words, options)"
        " VALUES (?, ?, ?, ?)",
        (question.strip(), target, config.DEFAULT_WORDS, json.dumps(options)))
    conn.commit()
    campaign_id = cur.lastrowid
    log_event(campaign_id, "DISPATCHEUR",
              f"Nouveau numéro : « {question.strip()} » — {target} textes, "
              f"fact-check {'activé' if options['fact_check'] else 'désactivé'}")
    engine.start(campaign_id)
    return RedirectResponse(f"/campaign/{campaign_id}", status_code=303)


@app.post("/campaign/{campaign_id}/cancel")
async def cancel_campaign(campaign_id: int):
    db().execute("UPDATE campaigns SET status = 'cancelled' WHERE id = ?",
                 (campaign_id,))
    db().commit()
    engine.cancel(campaign_id)
    return RedirectResponse(f"/campaign/{campaign_id}", status_code=303)


@app.post("/campaign/{campaign_id}/qcm")
async def answer_qcm(campaign_id: int, request: Request):
    form = await request.form()
    rows = db().execute(
        "SELECT phase, idx, options FROM qcm WHERE campaign_id = ? AND answer"
        " IS NULL ORDER BY id", (campaign_id,)).fetchall()
    if not rows:
        return RedirectResponse(f"/campaign/{campaign_id}", status_code=303)
    answers = []
    for row in rows:
        ans = form.get(f"answer_{row['idx']}", "")
        db().execute("UPDATE qcm SET answer = ? WHERE campaign_id = ? AND phase = ?"
                     " AND idx = ?", (str(ans)[:200], campaign_id, row["phase"], row["idx"]))
        answers.append(str(ans))
    db().commit()
    phase = rows[0]["phase"]
    log_event(campaign_id, "UTILISATEUR", f"QCM {phase} répondu : {answers}")

    if phase == "qcm1":
        engine._save_vars(campaign_id, {
            "angle_dominant": answers[0] if len(answers) > 0 else "",
            "public_cible": answers[1] if len(answers) > 1 else "",
            "ton_revue": answers[2] if len(answers) > 2 else "",
            "format_livre": answers[3] if len(answers) > 3 else "Dossier de revue"},
            "UTILISATEUR")
        engine._phase(campaign_id, "planification")
    elif phase == "qcm2":
        engine._save_vars(campaign_id, {
            "consigne_sommaire": answers[0] if answers else "",
            "angle_a_renforcer": answers[1] if len(answers) > 1 else ""},
            "UTILISATEUR")
        engine._phase(campaign_id, "production")
    elif phase == "qcm3":
        engine._save_vars(campaign_id, {
            "titre_choice": answers[0] if answers else "",
            "rubrique_ouverture": answers[1] if len(answers) > 1 else ""},
            "UTILISATEUR")
        engine._phase(campaign_id, "illustration")

    db().execute("UPDATE campaigns SET status = 'queued' WHERE id = ?",
                 (campaign_id,))
    db().commit()
    engine.start(campaign_id)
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
    counts = dict(conn.execute(
        "SELECT status, COUNT(*) AS c FROM texts WHERE campaign_id = ?"
        " GROUP BY status", (campaign_id,)).fetchall())
    done = counts.get("validated", 0) + counts.get("flagged_review", 0)
    experts = conn.execute(
        "SELECT name, domain, angle, justification FROM experts"
        " WHERE campaign_id = ? ORDER BY id", (campaign_id,)).fetchall()
    qcm_rows = conn.execute(
        "SELECT phase, idx, question, options, answer FROM qcm"
        " WHERE campaign_id = ? ORDER BY id", (campaign_id,)).fetchall()
    pending_qcm = [dict(r) for r in qcm_rows if r["answer"] is None]
    for r in pending_qcm:
        r["options"] = json.loads(r["options"])
    registre = {}
    for r in conn.execute(
            "SELECT family, value, count FROM registre WHERE campaign_id = ?"
            " ORDER BY family, count DESC", (campaign_id,)).fetchall():
        registre.setdefault(r["family"], []).append(
            {"value": r["value"], "count": r["count"]})
    texts = conn.execute(
        "SELECT n, title, expert, status, score, similarity, flagged, summary"
        " FROM texts WHERE campaign_id = ? AND status IN ('validated','flagged_review')"
        " ORDER BY n DESC LIMIT 12", (campaign_id,)).fetchall()
    events = conn.execute(
        "SELECT ts, agent, level, message FROM events WHERE campaign_id = ?"
        " ORDER BY id DESC LIMIT 60", (campaign_id,)).fetchall()
    workers = []
    for e in experts:
        row = conn.execute(
            "SELECT n, title FROM texts WHERE campaign_id = ? AND expert = ?"
            " AND status = 'writing' ORDER BY n LIMIT 1",
            (campaign_id, e["name"])).fetchone()
        workers.append({"name": e["name"], "current": dict(row) if row else None})
    try:
        rpms = await dispatcher.rpm_view()
    except Exception:  # noqa: BLE001
        rpms = []
    audit = None
    if camp["audit"]:
        try:
            audit = json.loads(camp["audit"])
        except Exception:  # noqa: BLE001
            pass
    return {
        "campaign": {"id": camp["id"], "question": camp["question"],
                     "target": camp["target"], "status": camp["status"],
                     "phase": camp["phase"], "titre_revue": camp["titre_revue"]},
        "counts": {"done": done, "writing": counts.get("writing", 0),
                   "pending": counts.get("pending", 0),
                   "flagged": counts.get("flagged_review", 0),
                   "total": camp["target"]},
        "experts": [dict(e) for e in experts], "workers": workers,
        "qcm": pending_qcm, "registre": registre,
        "texts": [dict(t) for t in texts], "events": [dict(e) for e in events],
        "rpm": rpms, "audit": audit,
    }


@app.get("/api/campaign/{campaign_id}/text/{n}")
async def get_text(campaign_id: int, n: int):
    row = db().execute(
        "SELECT n, title, expert, status, score, note, sources, similarity,"
        " content FROM texts WHERE campaign_id = ? AND n = ?",
        (campaign_id, n)).fetchone()
    if not row:
        return JSONResponse({"error": "not found"}, status_code=404)
    return dict(row)


@app.get("/revue/{campaign_id}", response_class=HTMLResponse)
async def revue_page(request: Request, campaign_id: int):
    data = revue.view(campaign_id)
    if not data:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request, "revue.html", data)


@app.get("/export/{campaign_id}.md", response_class=PlainTextResponse)
async def export_md(campaign_id: int):
    camp = db().execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    if not camp:
        return PlainTextResponse("introuvable", status_code=404)
    lines = [f"# {camp['titre_revue'] or 'SOCIOV1'} — {camp['question']}", "",
             "Revue de chercheurs produite par le comité SOCIOV1.", ""]
    if camp["edito"]:
        try:
            ed = json.loads(camp["edito"])
            if ed.get("une"):
                lines += [f"> {ed['une']}", ""]
            lines += ["## Édito", "", ed.get("edito", ""), ""]
        except Exception:  # noqa: BLE001
            pass
    imgs = images.for_campaign(campaign_id)
    if imgs.get("couverture"):
        lines += [f"![Couverture](/media/{imgs['couverture']})", ""]
    for stype, items in revue._sections(campaign_id, full=True).items():
        lines += ["", f"## Rubrique : {stype}", ""]
        if imgs.get(stype):
            lines += [f"![{stype}](/media/{imgs[stype]})", ""]
        for item in items:
            lines += [f"### {item['n']}. {item['title']}",
                      f"*{item['expert']} — {item['score']}/10*", "",
                      (item["body"] or ""), ""]
    sources = revue.sources_for(campaign_id)
    if sources:
        lines += ["", "## Sources consultées", ""]
        for i, s in enumerate(sources, 1):
            url = f" <{s['url']}>" if s["url"] else ""
            lines.append(f"{i}. [{s['kind']}] {s['title']}{url}")
    return "\n".join(lines)


@app.get("/export/{campaign_id}.html")
async def export_html(campaign_id: int):
    data = revue.view(campaign_id)
    if not data:
        return PlainTextResponse("introuvable", status_code=404)
    camp, sections = data["camp"], data["sections"]
    imgs = data["imgs"]
    parts = [f"<h1>{camp['titre_revue'] or 'SOCIOV1'}</h1>",
             f"<p class=chapo>{camp['question']}</p>"]
    if imgs.get("couverture"):
        parts.append(f"<img class=cover src=/media/{imgs['couverture']} alt=couverture>")
    if data.get("une"):
        parts.append(f"<p class=une>{data['une']}</p>")
    if data["edito"]:
        parts.append(f"<section class=edito><h2>Édito</h2><p>{data['edito']}</p></section>")
    for stype, items in sections.items():
        intro = data["intros"].get(stype, "")
        parts.append(f"<section><h2>{stype}</h2>")
        if imgs.get(stype):
            parts.append(f"<img class=rubrique-img src=/media/{imgs[stype]} alt={stype}>")
        if intro:
            parts.append(f"<p class=chapo>{intro}</p>")
        for item in items:
            paras = (item["body"] or "").split("\n\n")
            body = "".join(f"<p>{p}</p>" for p in paras)
            parts.append(f"<article><h3>{item['n']}. {item['title']}</h3>"
                         f"<p class=meta>{item['expert']} — {item['score']}/10</p>"
                         f"{body}</article>")
        parts.append("</section>")
    if data.get("sources"):
        parts.append("<section class=sources><h2>Sources consultées</h2><ol>")
        for s in data["sources"]:
            link = (f"<a href='{s['url']}'>{s['title']}</a>"
                    if s["url"] else s["title"])
            parts.append(f"<li>[{s['kind']}] {link}</li>")
        parts.append("</ol></section>")
    style = ("body{font-family:Georgia,serif;max-width:860px;margin:2rem auto;"
             "line-height:1.65;color:#111}h1,h2,h3{color:#0a5c5c}.chapo{font-style:"
             "italic;color:#444}.meta{color:#777;font-size:.85em}.une{border-left:"
             "3px solid #0a5c5c;padding-left:1rem;font-size:1.05em}.edito{border-left:"
             "3px solid #0a5c5c;padding-left:1rem}article{border-top:1px solid #ccc;"
             "padding-top:.8rem;margin-top:1rem}article p{text-align:justify}"
             ".lead::first-letter{font-size:2.4em;float:left;line-height:.85;"
             "padding-right:.08em;color:#0a5c5c;font-weight:700}"
             "img.cover{width:100%;max-height:340px;object-fit:cover}"
             "img.rubrique-img{width:180px;float:right;margin:0 0 .6rem .8rem;"
             "border:1px solid #ccc}.sources{border-top:1px solid #ccc;"
             "margin-top:2rem;padding-top:.8rem}.sources a{color:#0a5c5c}"
             ".sources li{margin:.25rem 0;overflow-wrap:anywhere}")
    html = (f"<!doctype html><html lang=fr><head><meta charset=utf-8>"
            f"<title>{camp['titre_revue'] or 'SOCIOV1'}</title>"
            f"<style>{style}</style></head><body>{''.join(parts)}</body></html>")
    return HTMLResponse(html)


@app.get("/keys", response_class=HTMLResponse)
async def keys_page(request: Request):
    keys = db().execute(
        "SELECT k.*, COALESCE(s.requests_ok, 0) AS ok, COALESCE(s.requests_fail, 0) AS fails"
        " FROM api_keys k LEFT JOIN key_stats s ON s.key_id = k.id ORDER BY k.id").fetchall()
    return templates.TemplateResponse(request, "keys.html", {"keys": keys})


@app.post("/keys/add")
async def keys_add(api_key: str = Form(...), label: str = Form(""),
                   rpm_limit: int = Form(config.DEFAULT_RPM_PER_KEY)):
    keys = [line.strip() for line in api_key.splitlines() if line.strip()]
    added = 0
    for i, key in enumerate(keys):
        key_label = label.strip() or "clé"
        suffix = f" {i + 1}" if len(keys) > 1 else ""
        db().execute("INSERT INTO api_keys(api_key, label, rpm_limit) VALUES (?, ?, ?)",
                     (key, f"{key_label}{suffix}", max(1, rpm_limit)))
        added += 1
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


def main() -> None:
    uvicorn.run(app, host="127.0.0.1", port=8601, log_level="info")


if __name__ == "__main__":
    main()
