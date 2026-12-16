"""Moteur de campagne : orchestre le pipeline VOANH en tâche de fond.

Phases : planification → supervision → production → synthèse.
Les 10 ouvriers tournent en parallèle, chacun épinglé à sa clé API :
RPM individuel strict, 1 requête simultanée par clé.
"""
from __future__ import annotations

import asyncio
import json
import time

from . import agents, config
from .db import db, log_event
from .dispatcher import dispatcher, extract_json

RUNNING: dict[int, asyncio.Task] = {}


def _set(campaign_id: int, **fields) -> None:
    sets = ", ".join(f"{k} = ?" for k in fields)
    db().execute(f"UPDATE campaigns SET {sets} WHERE id = ?",
                 (*fields.values(), campaign_id))
    db().commit()


def _variables(campaign_id: int) -> str:
    rows = db().execute(
        "SELECT name, value FROM variables WHERE campaign_id = ? ORDER BY name",
        (campaign_id,)).fetchall()
    return "\n".join(f"- {r['name']} : {r['value']}" for r in rows) or "(aucune)"


def _used_phrases(campaign_id: int) -> str:
    rows = db().execute(
        "SELECT DISTINCT phrase FROM used_phrases WHERE campaign_id = ?"
        " ORDER BY id DESC LIMIT 30", (campaign_id,)).fetchall()
    return "\n".join(f"- {r['phrase']}" for r in rows) or "(campagne neuve : tu inaugures le style)"


def _remember_phrases(campaign_id: int, slogans) -> None:
    for s in slogans[:5]:
        if isinstance(s, str) and s.strip():
            db().execute(
                "INSERT INTO used_phrases(campaign_id, phrase) VALUES (?, ?)",
                (campaign_id, s.strip()[:160]))
    db().commit()


def _save_variables(campaign_id: int, data: dict, author: str) -> int:
    n = 0
    for name, value in data.items():
        if not isinstance(name, str):
            continue
        if isinstance(value, (list, tuple)):
            value = ", ".join(str(v) for v in value)
        if not isinstance(value, (str, int, float)):
            continue
        db().execute(
            "INSERT INTO variables(campaign_id, name, value, updated_by)"
            " VALUES (?, ?, ?, ?)"
            " ON CONFLICT(campaign_id, name) DO UPDATE SET value = excluded.value,"
            " updated_by = excluded.updated_by, updated_at = datetime('now')",
            (campaign_id, name.strip()[:60], str(value)[:400], author))
        n += 1
    db().commit()
    return n


def _phase(campaign_id: int, phase: str) -> None:
    _set(campaign_id, phase=phase)
    log_event(campaign_id, "DISPATCHEUR", f"Phase : {phase}")


async def _llm(campaign_id: int, agent: str, messages: list[dict],
               max_tokens: int = 2000, key=None, temperature: float = 0.85) -> str:
    text, _ = await dispatcher.call(messages, max_tokens=max_tokens,
                                    temperature=temperature, key=key)
    log_event(campaign_id, agent,
                 (text[:120] + "…") if len(text) > 120 else text)
    return text


async def _plan(campaign_id: int, subject: str, target: int, words: int) -> None:
    _phase(campaign_id, "planification — variables auto-générées")
    raw = await _llm(campaign_id, "PLANIFICATEUR", [
        {"role": "system", "content": agents.VARIABLES_PROMPT},
        {"role": "user", "content": f"SUJET : {subject}\n{target} textes de {words} mots."}],
        max_tokens=900)
    data = extract_json(raw)
    saved = _save_variables(campaign_id, data if isinstance(data, dict) else {}, "PLANIFICATEUR")
    log_event(campaign_id, "PLANIFICATEUR",
                 f"{saved} variables auto-écrites (auto-programmation)")

    _phase(campaign_id, "planification — sommaire des 200 textes")
    n = 0
    batch = config.PLANNER_BATCH
    while n < target:
        count = min(batch, target - n)
        raw = await _llm(campaign_id, "PLANIFICATEUR", [
            {"role": "system", "content": agents.PLANIFICATEUR.format(
                theme=config.THEME, count=count)},
            {"role": "user", "content":
                f"SUJET : {subject}\nNumérote de {n + 1} à {n + count}.\n"
                f"Variables de campagne :\n{_variables(campaign_id)}"}],
            max_tokens=2400)
        data = extract_json(raw)
        items = data if isinstance(data, list) else []
        for item in items:
            try:
                num = int(item.get("n", n + 1))
            except (TypeError, ValueError):
                continue
            if not (n < num <= target):
                continue
            title = str(item.get("title", "")).strip()
            if not title:
                continue
            db().execute(
                "INSERT INTO outline(campaign_id, n, title, angle) VALUES (?, ?, ?, ?)"
                " ON CONFLICT(campaign_id, n) DO UPDATE SET title = excluded.title,"
                " angle = excluded.angle",
                (campaign_id, num, title[:200],
                 str(item.get("angle", "")).strip()[:300]))
            db().execute(
                "INSERT INTO texts(campaign_id, n, title, status) VALUES (?, ?, ?, 'pending')"
                " ON CONFLICT(campaign_id, n) DO UPDATE SET title = excluded.title",
                (campaign_id, num, title[:200]))
            n = max(n, num)
        db().commit()
        done = db().execute("SELECT COUNT(*) FROM outline WHERE campaign_id = ?",
                            (campaign_id,)).fetchone()[0]
        log_event(campaign_id, "PLANIFICATEUR",
                     f"Sommaire : {done}/{target} titres générés")
    log_event(campaign_id, "PLANIFICATEUR", "Sommaire complet", "ok")


async def _supervise(campaign_id: int, subject: str, target: int) -> str:
    _phase(campaign_id, "supervision")
    titles = "\n".join(
        f"{r['n']}. {r['title']} — {r['angle']}"
        for r in db().execute(
            "SELECT n, title, angle FROM outline WHERE campaign_id = ? ORDER BY n",
            (campaign_id,)).fetchall())
    notes = await _llm(campaign_id, "SUPERVISEUR", [
        {"role": "system", "content": agents.SUPERVISEUR.format(count=target, subject=subject)},
        {"role": "user", "content": titles}], max_tokens=600)
    log_event(campaign_id, "SUPERVISEUR", "Notes transmises aux ouvriers", "ok")
    return notes


async def _produce_one(campaign_id: int, subject: str, words: int, notes: str,
                       worker: str, key, item, prev) -> None:
    n = item["n"]
    used = _used_phrases(campaign_id)
    db().execute("UPDATE texts SET status = 'writing', worker = ?"
                 " WHERE campaign_id = ? AND n = ?", (worker, campaign_id, n))
    db().commit()
    log_event(campaign_id, worker, f"Écrit le texte n°{n} : {item['title']}")

    variables = _variables(campaign_id)
    content = await _llm(campaign_id, worker, [
        {"role": "system", "content": agents.WORKER.format(
            name=worker, theme=config.THEME, n=n, subject=subject,
            variables=variables, used=used, title=item["title"], angle=item["angle"],
            prev_n=prev["n"] if prev else "—",
            prev_title=prev["title"] if prev else "premier texte",
            words=words, rules=config.ANTI_MECHANICAL_RULES, supervisor=notes)}],
        max_tokens=2000, key=key, temperature=0.9)

    verdict = {"score": 5, "verdict": "ok", "reason": ""}
    attempts = 0
    for attempt in (1, 2):
        attempts = attempt
        try:
            raw = await _llm(campaign_id, "VÉRIFICATEUR", [
                {"role": "system", "content": agents.VERIFY.format(
                    subject=subject, title=item["title"],
                    rules=config.ANTI_MECHANICAL_RULES[:160])},
                {"role": "user", "content": content}], max_tokens=300,
                key=key, temperature=0.3)
            parsed = extract_json(raw)
            if isinstance(parsed, dict) and "verdict" in parsed:
                verdict = parsed
                verdict["score"] = int(parsed.get("score") or 0)
        except Exception as exc:  # noqa: BLE001
            log_event(campaign_id, "VÉRIFICATEUR", f"Indisponible : {exc}", "warn")
            verdict = {"score": 5, "verdict": "ok", "reason": ""}
            break
        if verdict.get("verdict") == "ok" and verdict.get("coquilles") != "oui" or attempt == 2:
            break
        log_event(campaign_id, "VÉRIFICATEUR",
                     f"n°{n} refusé ({verdict.get('score')}/10) : {verdict.get('reason')}", "warn")
        content = await _llm(campaign_id, worker, [
            {"role": "system", "content": agents.REWRITE.format(
                name=worker, reason=verdict.get("reason", ""), n=n,
                title=item["title"], words=words, used=_used_phrases(campaign_id),
                rules=config.ANTI_MECHANICAL_RULES, content=content)}],
            max_tokens=2000, key=key, temperature=0.95)

    status = "validated" if verdict.get("verdict") == "ok" else "forced"
    note = f"score {verdict.get('score')}/10 — {verdict.get('reason', '')}"
    if verdict.get("coquilles") == "oui" and status == "forced":
        note += " — coquilles signalées, réécriture forcée"
    db().execute(
        "UPDATE texts SET content = ?, status = ?, score = ?, attempts = ?, note = ?,"
        " updated_at = datetime('now') WHERE campaign_id = ? AND n = ?",
        (content, status, verdict.get("score"), attempts, note, campaign_id, n))
    db().commit()
    _remember_phrases(campaign_id, verdict.get("slogans") or [])
    log_event(campaign_id, worker,
                 f"n°{n} validé — score {verdict.get('score')}/10", "ok")


async def _accelerate(campaign_id: int, subject: str, target: int) -> None:
    done = db().execute(
        "SELECT COUNT(*) FROM texts WHERE campaign_id = ? AND status IN ('validated','forced')",
        (campaign_id,)).fetchone()[0]
    scores = db().execute(
        "SELECT AVG(score) FROM texts WHERE campaign_id = ? AND score IS NOT NULL",
        (campaign_id,)).fetchone()[0]
    raw = await _llm(campaign_id, "ACCÉLÉRATEUR", [
        {"role": "system", "content": agents.ACCELERATEUR.format(
            subject=subject, done=done, target=target,
            scores=f"{scores:.1f}/10" if scores else "n/a")}],
        max_tokens=500, temperature=0.6)
    data = extract_json(raw)
    if isinstance(data, dict) and not data.get("keep"):
        data.pop("keep", None)
        saved = _save_variables(campaign_id, data, "ACCÉLÉRATEUR")
        if saved:
            log_event(campaign_id, "ACCÉLÉRATEUR",
                         f"Campagne reprogrammée : {saved} variables réécrites", "warn")


async def _worker_loop(campaign_id: int, subject: str, words: int, notes: str,
                       index: int, key) -> None:
    worker = agents.worker_name(index)
    while True:
        row = db().execute("SELECT status FROM campaigns WHERE id = ?",
                           (campaign_id,)).fetchone()
        if not row or row["status"] not in ("running", "queued"):
            return
        item = db().execute(
            "SELECT o.n, o.title, o.angle FROM outline o JOIN texts t"
            " ON t.campaign_id = o.campaign_id AND t.n = o.n"
            " WHERE o.campaign_id = ? AND t.status = 'pending' ORDER BY o.n LIMIT 1",
            (campaign_id,)).fetchone()
        if not item:
            return
        prev = db().execute(
            "SELECT n, title FROM outline WHERE campaign_id = ? AND n < ?"
            " ORDER BY n DESC LIMIT 1", (campaign_id, item["n"])).fetchone()
        try:
            await _produce_one(campaign_id, subject, words, notes, worker, key, item, prev)
        except Exception as exc:  # noqa: BLE001
            log_event(campaign_id, worker, f"Erreur n°{item['n']} : {exc}", "error")
            db().execute("UPDATE texts SET status = 'pending' WHERE campaign_id = ? AND n = ?",
                         (campaign_id, item["n"]))
            db().commit()
            await asyncio.sleep(3)


async def _run(campaign_id: int) -> None:
    conn = db()
    camp = conn.execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    subject, target, words = camp["subject"], camp["target"], camp["words"]
    _set(campaign_id, status="running")
    try:
        await _plan(campaign_id, subject, target, words)
        notes = await _supervise(campaign_id, subject, target)

        _phase(campaign_id, "production — 10 ouvriers en parallèle")
        keys = await dispatcher.refresh()
        if not keys:
            raise RuntimeError("Aucune clé API active : ajoute des clés dans l'Admin")
        tasks = [asyncio.create_task(_worker_loop(
            campaign_id, subject, words, notes, i, keys[i % len(keys)]))
            for i in range(min(10, len(keys)))]
        last_accel = 0
        while any(not t.done() for t in tasks):
            await asyncio.sleep(5)
            if not any(not t.done() for t in tasks):
                break
            done = db().execute(
                "SELECT COUNT(*) FROM texts WHERE campaign_id = ? AND status IN"
                " ('validated','forced')", (campaign_id,)).fetchone()[0]
            if done - last_accel >= 50 and done < target:
                last_accel = done
                await _accelerate(campaign_id, subject, target)
        for t in tasks:
            t.cancel()

        _phase(campaign_id, "synthèse finale")
        done = db().execute(
            "SELECT COUNT(*) FROM texts WHERE campaign_id = ? AND status IN"
            " ('validated','forced')", (campaign_id,)).fetchone()[0]
        titles = "\n".join(
            f"{r['n']}. {r['title']}" for r in conn.execute(
                "SELECT n, title FROM outline WHERE campaign_id = ? ORDER BY n",
                (campaign_id,)).fetchall())
        synthesis = await _llm(campaign_id, "SYNTHÉTISEUR", [
            {"role": "system", "content": agents.SYNTHETISEUR.format(
                subject=subject, done=done, titles=titles[:6000])}],
            max_tokens=1200)
        _set(campaign_id, synthesis=synthesis, status="done",
             phase="terminée", finished_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        log_event(campaign_id, "SYNTHÉTISEUR", "Recherche terminée", "ok")
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001
        log_event(campaign_id, "DISPATCHEUR", f"Campagne arrêtée : {exc}", "error")
        _set(campaign_id, status="error", phase=f"erreur : {exc}")


def start(campaign_id: int) -> bool:
    if campaign_id in RUNNING and not RUNNING[campaign_id].done():
        return False
    RUNNING[campaign_id] = asyncio.get_event_loop().create_task(_run(campaign_id))
    return True


def cancel(campaign_id: int) -> None:
    task = RUNNING.get(campaign_id)
    if task and not task.done():
        task.cancel()
    log_event(campaign_id, "DISPATCHEUR", "Campagne annulée par l'utilisateur", "warn")
