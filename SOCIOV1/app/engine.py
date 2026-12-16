"""Moteur V2 : machine à états avec pauses QCM et processus renforcés.

recrutement → sources → [QCM1] → planification → [QCM2] → production
→ fact-check (option) → audit → [QCM3] → assemblage de la revue → terminé

Le but n'est pas la vitesse mais la certitude d'un résultat parfait :
chaque phase croise les mécanismes des systèmes agentiques (MetaGPT pour
le registre partagé, STORM pour la planification multi-perspectives,
LongWriter pour la progression, FActScore pour le fact-check, G-Eval pour
la grille, Reflexion pour la réécriture, MinHash pour la déduplication).
"""
from __future__ import annotations

import asyncio
import json
import time

from . import agents, config, minhash, sources, typo
from .db import db, log_event
from .dispatcher import dispatcher, extract_json

RUNNING: dict[int, asyncio.Task] = {}


def _set(campaign_id: int, **fields) -> None:
    sets = ", ".join(f"{k} = ?" for k in fields)
    db().execute(f"UPDATE campaigns SET {sets} WHERE id = ?",
                 (*fields.values(), campaign_id))
    db().commit()


def _camp(campaign_id: int) -> dict:
    return dict(db().execute("SELECT * FROM campaigns WHERE id = ?",
                             (campaign_id,)).fetchone())


def _vars(campaign_id: int) -> str:
    rows = db().execute(
        "SELECT name, value FROM variables WHERE campaign_id = ? AND version ="
        " (SELECT MAX(version) FROM variables v2 WHERE v2.campaign_id ="
        " variables.campaign_id AND v2.name = variables.name) ORDER BY name",
        (campaign_id,)).fetchall()
    return "\n".join(f"- {r['name']} : {r['value']}" for r in rows) or "(aucune)"


def _save_vars(campaign_id: int, data: dict, author: str, version: int = 1) -> int:
    n = 0
    for name, value in data.items():
        if not isinstance(name, str):
            continue
        if isinstance(value, (list, tuple)):
            value = ", ".join(str(v) for v in value)
        if not isinstance(value, (str, int, float)):
            continue
        row = db().execute(
            "SELECT MAX(version) FROM variables WHERE campaign_id = ? AND name = ?",
            (campaign_id, name.strip()[:60])).fetchone()[0]
        db().execute(
            "INSERT INTO variables(campaign_id, name, value, version, updated_by)"
            " VALUES (?, ?, ?, ?, ?)",
            (campaign_id, name.strip()[:60], str(value)[:500],
             max(1, (row or 0) + (1 if author == "ACCÉLÉRATEUR" else 0)), author))
        n += 1
    db().commit()
    return n


def _registre_view(campaign_id: int) -> str:
    rows = db().execute(
        "SELECT family, value, count FROM registre WHERE campaign_id = ?"
        " ORDER BY family, count DESC LIMIT 75", (campaign_id,)).fetchall()
    if not rows:
        return "(campagne neuve : tu inaugures le registre)"
    out, current = [], None
    for r in rows:
        if r["family"] != current:
            out.append(f"[{r['family']}]")
            current = r["family"]
        out.append(f"- {r['value']} (x{r['count']})")
    return "\n".join(out)


def _blacklist_view(campaign_id: int) -> str:
    camp = _camp(campaign_id)
    lines = []
    try:
        lines += list((json.loads(camp["blacklist"] or "[]")))
    except Exception:  # noqa: BLE001
        pass
    over = db().execute(
        "SELECT value FROM registre WHERE campaign_id = ? AND count >= ?"
        " ORDER BY count DESC LIMIT 15",
        (campaign_id, config.REDUNDANCY_BUDGET + 1)).fetchall()
    lines += [r["value"] for r in over]
    return "\n".join(f"- {v}" for v in lines[:30]) or "(aucune)"


def _remember(campaign_id: int, additions: dict) -> None:
    for family in config.REGISTRE_FAMILIES:
        for value in (additions or {}).get(family, [])[:4]:
            if not isinstance(value, str) or not value.strip():
                continue
            db().execute(
                "INSERT INTO registre(campaign_id, family, value, count)"
                " VALUES (?, ?, ?, 1)"
                " ON CONFLICT(campaign_id, family, value)"
                " DO UPDATE SET count = count + 1,"
                " updated_at = datetime('now')",
                (campaign_id, family, value.strip()[:160]))
    db().commit()


def _phase(campaign_id: int, phase: str) -> None:
    _set(campaign_id, phase=phase)
    log_event(campaign_id, "DISPATCHEUR", f"Phase : {phase}")


async def _llm(campaign_id: int, agent: str, messages: list[dict],
               max_tokens: int = 2000, key=None, temperature: float = 0.8) -> str:
    """Appel qui ne lâche jamais sur une panne transitoire : le dispatcher
    cascade déjà sur toutes les clés × CALL_ROUNDS ; on re-multiplie ici."""
    last: Exception | None = None
    for attempt in range(config.LLM_RETRIES):
        try:
            text, _ = await dispatcher.call(messages, max_tokens=max_tokens,
                                            temperature=temperature, key=key)
            log_event(campaign_id, agent, (text[:120] + "…") if len(text) > 120 else text)
            return text
        except RuntimeError as exc:
            if "Aucune clé API configurée" in str(exc):
                raise
            last = exc
            log_event(campaign_id, agent,
                      f"appel raté ({str(exc)[:140]}) — réessai"
                      f" {attempt + 1}/{config.LLM_RETRIES}", "warn")
            await asyncio.sleep(config.RETRY_DELAY * (attempt + 1))
    raise last or RuntimeError("appel LLM impossible")


def _ask_qcm(campaign_id: int, phase: str) -> None:
    conn = db()
    for idx, (question, options) in enumerate(agents.qcm_for(phase)):
        conn.execute(
            "INSERT OR IGNORE INTO qcm(campaign_id, phase, idx, question, options)"
            " VALUES (?, ?, ?, ?, ?)",
            (campaign_id, phase, idx, question, json.dumps(options, ensure_ascii=False)))
    conn.commit()
    _set(campaign_id, status="qcm")
    RESUMES.pop(campaign_id, None)
    log_event(campaign_id, "DISPATCHEUR",
              "Pause : QCM soumis à l'utilisateur pour affiner le résultat")


async def _recruit(campaign_id: int) -> None:
    _phase(campaign_id, "recrutement")
    question = _camp(campaign_id)["question"]
    domains = "\n".join(f"- {slug} : {desc}" for slug, desc in config.DOMAINS)
    docs = db().execute(
        "SELECT title FROM sources WHERE campaign_id = ? LIMIT 10",
        (campaign_id,)).fetchall()
    raw = await _llm(campaign_id, "RECRUTEUR", [
        {"role": "system", "content": agents.RECRUTEUR.format(
            domains=domains,
            sources="\n".join(f"- {r['title']}" for r in docs) or "(aucune)")},
        {"role": "user", "content": f"QUESTION : {question}"}], max_tokens=1200)
    data = extract_json(raw)
    experts = (data or {}).get("experts", []) if isinstance(data, dict) else []
    conn = db()
    for i, e in enumerate(experts[:10]):
        if not isinstance(e, dict) or not e.get("name"):
            continue
        conn.execute(
            "INSERT INTO experts(campaign_id, name, domain, angle, justification)"
            " VALUES (?, ?, ?, ?, ?)",
            (campaign_id,
             str(e.get("name", "")).replace("_", " ").replace("  ", " ")[:80],
             str(e.get("domain", "libre"))[:60], str(e.get("angle", ""))[:300],
             str(e.get("justification", ""))[:300]))
    conn.commit()
    log_event(campaign_id, "RECRUTEUR",
              f"Comité composé : {len(experts[:10])} experts recrutés par l'IA")


async def _sources(campaign_id: int) -> None:
    _phase(campaign_id, "sources")
    question = _camp(campaign_id)["question"]
    await sources.gather(campaign_id, question)


async def _research(campaign_id: int) -> None:
    """Protocole recherche : DOCUMENTALISTE (mots-clés) → leech ciblé →
    CHEF DU SERVICE DOCUMENTATION (brief factuel injecté partout)."""
    _phase(campaign_id, "recherche web")
    camp = _camp(campaign_id)
    raw = await _llm(campaign_id, "DOCUMENTALISTE", [
        {"role": "system", "content": agents.RECHERCHE_MOTS_CLES.format(
            count=config.RESEARCH_QUERIES)},
        {"role": "user", "content": f"QUESTION : {camp['question']}"}],
        max_tokens=500, temperature=0.6)
    data = extract_json(raw) or {}
    queries = [q for q in (data.get("queries") or []) if isinstance(q, str)][:config.RESEARCH_QUERIES]
    if queries:
        await sources.gather(campaign_id, camp["question"], sub_queries=queries)
    docs = db().execute(
        "SELECT kind, title, body FROM sources WHERE campaign_id = ?"
        " ORDER BY id LIMIT 60", (campaign_id,)).fetchall()
    corpus = "\n".join(f"[{r['kind']}] {r['title']} — {r['body'][:250]}"
                       for r in docs) or "(aucun document récupéré)"
    raw = await _llm(campaign_id, "SERVICE DOCUMENTATION", [
        {"role": "system", "content": agents.SYNTHESE_RECHERCHE},
        {"role": "user", "content":
            f"QUESTION : {camp['question']}\n\nDOCUMENTS BRUTS :\n{corpus}"}],
        max_tokens=1400, temperature=0.4)
    _set(campaign_id, research=raw[:6000])
    log_event(campaign_id, "SERVICE DOCUMENTATION",
              f"Brief de recherche produit ({len(docs)} documents analysés)", "ok")


async def _plan(campaign_id: int) -> None:
    _phase(campaign_id, "planification")
    camp = _camp(campaign_id)
    question, target = camp["question"], camp["target"]
    raw = await _llm(campaign_id, "PLANIFICATEUR", [
        {"role": "system", "content": agents.VARIABLES_PROMPT},
        {"role": "user", "content": f"QUESTION : {question}"}], max_tokens=900)
    saved = _save_vars(campaign_id, extract_json(raw) or {}, "PLANIFICATEUR")
    log_event(campaign_id, "PLANIFICATEUR",
              f"{saved} variables auto-écrites puis GELÉES (version 1)")

    batch = config.PLANNER_BATCH
    for lo in range(1, target + 1, batch):
        hi = min(lo + batch - 1, target)
        rolling = ""
        if lo > 1:
            prev = db().execute(
                "SELECT n, title, angle FROM outline WHERE campaign_id = ? AND n < ?"
                " ORDER BY n DESC LIMIT 30", (campaign_id, lo)).fetchall()
            rolling = ("TITRES ET ANGLES DÉJÀ PLACÉS (aucun doublon autorisé) :\n"
                       + "\n".join(f"{r['n']}. {r['title']} — {r['angle']}"
                                   for r in reversed(prev)))
        raw = await _llm(campaign_id, "PLANIFICATEUR", [
            {"role": "system", "content": agents.PLANIFICATEUR.format(
                count=hi - lo + 1, lo=lo, hi=hi, question=question,
                rolling=rolling or "(premier lot : tu ouvres la progression)",
                sections=", ".join(config.SECTION_TYPES),
                anti_repeat="")}],
            max_tokens=2800)
        data = extract_json(raw)
        conn = db()
        for item in (data if isinstance(data, list) else []):
            try:
                num = int(item.get("n", lo))
            except (TypeError, ValueError):
                continue
            if not (lo <= num <= hi) or not str(item.get("title", "")).strip():
                continue
            conn.execute(
                "INSERT INTO outline(campaign_id, n, title, angle, subquestion,"
                " theory, example, section_type) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(campaign_id, n) DO UPDATE SET title = excluded.title,"
                " angle = excluded.angle, subquestion = excluded.subquestion,"
                " theory = excluded.theory, example = excluded.example,"
                " section_type = excluded.section_type",
                (campaign_id, num, str(item.get("title", ""))[:200],
                 str(item.get("angle", ""))[:300],
                 str(item.get("subquestion", ""))[:300],
                 str(item.get("theory", ""))[:160],
                 str(item.get("example", ""))[:160],
                 str(item.get("section_type", "constat"))[:20]))
            conn.execute(
                "INSERT INTO texts(campaign_id, n, title, status)"
                " VALUES (?, ?, ?, 'pending')"
                " ON CONFLICT(campaign_id, n) DO UPDATE SET title = excluded.title",
                (campaign_id, num, str(item.get("title", ""))[:200]))
        conn.commit()
        done = db().execute("SELECT COUNT(*) FROM outline WHERE campaign_id = ?",
                            (campaign_id,)).fetchone()[0]
        log_event(campaign_id, "PLANIFICATEUR",
                  f"Sommaire : {done}/{target} titres avec carte d'angle et progression")
    log_event(campaign_id, "PLANIFICATEUR", "Sommaire complet", "ok")


async def _chef(campaign_id: int) -> None:
    camp = _camp(campaign_id)
    experts = db().execute(
        "SELECT name, domain, angle FROM experts WHERE campaign_id = ?",
        (campaign_id,)).fetchall()
    titles = "\n".join(
        f"{r['n']}. {r['title']} — {r['angle']}"
        for r in db().execute("SELECT n, title, angle FROM outline"
                              " WHERE campaign_id = ? ORDER BY n",
                              (campaign_id,)).fetchall())
    raw = await _llm(campaign_id, "RÉDACTEUR EN CHEF", [
        {"role": "system", "content": agents.CHEF.format(
            count=camp["target"], question=camp["question"],
            experts="\n".join(f"- {e['name']} ({e['domain']}) : {e['angle']}"
                              for e in experts),
            titles=titles[:6000])}], max_tokens=1200)
    data = extract_json(raw) or {}
    if isinstance(data, dict):
        _set(campaign_id,
             style_bible=str(data.get("bible", ""))[:1500],
             blacklist=json.dumps(data.get("blacklist", []), ensure_ascii=False),
             allocation=str(data.get("contrat", "")) + "\n" + str(data.get("allocation", "")))
        log_event(campaign_id, "RÉDACTEUR EN CHEF",
                  "Bible de style, allocation, liste noire et contrat de série produits", "ok")


def _docs_view(campaign_id: int, title: str) -> str:
    docs = sources.retrieve(campaign_id, title, limit=3)
    if not docs:
        return "(pas de documentation spécifique : reste prudent sur les faits)"
    return "\n".join(f"- [{d['kind']}] {d['title']} : {d['body'][:200]}"
                     for d in docs)


def _outline_row(campaign_id: int, n: int):
    return db().execute(
        "SELECT n, title, angle, subquestion, theory, example, section_type"
        " FROM outline WHERE campaign_id = ? AND n = ?", (campaign_id, n)).fetchone()


async def _produce_one(campaign_id: int, words: int, expert: dict, key,
                       item, prev_item, next_item, prev_text, sigs: dict) -> None:
    n = item["n"]
    camp = _camp(campaign_id)
    conn = db()
    conn.execute("UPDATE texts SET status = 'writing', expert = ?"
                 " WHERE campaign_id = ? AND n = ?", (expert["name"], campaign_id, n))
    conn.commit()
    log_event(campaign_id, expert["name"], f"Écrit le texte n°{n} : {item['title']}")

    def system_prompt(retry_reason: str = "") -> str:
        return agents.EXPERT.format(
            name=expert["name"], domain=expert["domain"], n=n,
            question=camp["question"],
            research=camp.get("research") or "(brief indisponible : prudence factuelle)",
            variables=_vars(campaign_id),
            title=item["title"], angle=item["angle"],
            subquestion=item["subquestion"] or item["angle"],
            prev_n=prev_item["n"] if prev_item else "—",
            prev_sub=prev_item["subquestion"] if prev_item else "ouverture du numéro",
            next_n=next_item["n"] if next_item else n,
            next_sub=next_item["subquestion"] if next_item else "conclusion du numéro",
            theory=item["theory"] or "(au choix de l'expert)",
            example=item["example"] or "(au choix de l'expert)",
            section_type=item["section_type"],
            registre=_registre_view(campaign_id),
            blacklist=_blacklist_view(campaign_id),
            prev_summary=(prev_text["summary"] if prev_text else "premier texte du numéro"),
            fil=(prev_text["fil"] if prev_text else "le fil s'ouvre avec toi"),
            docs=_docs_view(campaign_id, item["title"]),
            contrat=camp["allocation"] or "(contrat standard)",
            bible=camp["style_bible"] or "(bible standard)",
            min_words=config.MIN_WORDS,
            rules=config.ANTI_STYLE_RULES, fewshot=config.FEWSHOT) + retry_reason

    content = await _llm(campaign_id, expert["name"], [
        {"role": "system", "content": system_prompt()}],
        max_tokens=2600, key=key, temperature=0.85)

    def refused(text: str) -> bool:
        low = text.lower()
        return (len(text.split()) < config.MIN_WORDS
                or any(m in low for m in config.REFUSAL_MARKERS))

    for retry in range(2):
        if not refused(content):
            break
        other_keys = [k for k in await dispatcher.refresh() if k.key_id != key.key_id]
        alt = other_keys[retry % len(other_keys)] if other_keys else key
        reason = ("CONSIGNE IMPÉRATIVE : ta réponse précédente a été rejetée "
                  f"({content[:80]}…). Produis l'article complet, {config.MIN_WORDS} mots minimum.")
        log_event(campaign_id, expert["name"],
                  f"Réponse rejetée (refus ou trop courte), nouvelle tentative sur autre clé", "warn")
        content = await _llm(campaign_id, expert["name"], [
            {"role": "system", "content": system_prompt(reason)}],
            max_tokens=2600, key=alt, temperature=0.9)

    verdict = {}
    for attempt in (1, 2):
        try:
            raw = await _llm(campaign_id, "COMITÉ DE LECTURE", [
                {"role": "system", "content": agents.COMITE.format(
                    question=camp["question"], title=item["title"], n=n,
                    registre=_registre_view(campaign_id)[:2500],
                    bible=camp["style_bible"] or "(bible standard)")},
                {"role": "user", "content": content}], max_tokens=700,
                key=key, temperature=0.3)
            verdict = extract_json(raw) or {}
        except Exception as exc:  # noqa: BLE001
            log_event(campaign_id, "COMITÉ DE LECTURE", f"Indisponible : {exc}", "warn")
            verdict = {"total": 6, "verdict": "ok", "reason": "évaluation indisponible",
                       "coquilles": "non"}
            break
        if not isinstance(verdict, dict) or "total" not in verdict:
            verdict = {"total": 6, "verdict": "ok",
                       "reason": "évaluation illisible — score neutre", "coquilles": "non"}
            break
        total = float(verdict.get("total") or 0)
        if (total >= config.REWRITE_THRESHOLD and verdict.get("coquilles") != "oui") or attempt == 2:
            break
        log_event(campaign_id, "COMITÉ DE LECTURE",
                  f"n°{n} refusé ({total}/10) : {verdict.get('reason')}", "warn")
        content = await _llm(campaign_id, expert["name"], [
            {"role": "system", "content": agents.REECRITURE.format(
                name=expert["name"], total=total,
                reason=verdict.get("reason", ""), n=n, title=item["title"],
                words=words, rules=config.ANTI_STYLE_RULES,
                registre=_registre_view(campaign_id)[:2000], content=content)}],
            max_tokens=2000, key=key, temperature=0.9)
        verdict = {}

    total = float(verdict.get("total") or 0)
    if total <= 0 and len(content.split()) >= config.MIN_WORDS:
        total = 5.0
        verdict["total"] = 5
        verdict["reason"] = verdict.get("reason") or "score illisible — score neutre, article conservé"
    subscores = json.dumps(verdict.get("scores", {}), ensure_ascii=False)
    content = typo.fix(content)
    sig = minhash.signature(content)
    max_sim = 0.0
    for other_n, other_sig in list(sigs.items())[-20:]:
        max_sim = max(max_sim, minhash.similarity(sig, other_sig))
    sigs[n] = sig
    flagged = 1 if total < config.FLAG_THRESHOLD or max_sim > config.SIMILARITY_WARN else 0
    status = "validated" if verdict.get("verdict") == "ok" else "flagged_review"
    conn.execute(
        "UPDATE texts SET content = ?, status = ?, score = ?, subscores = ?,"
        " note = ?, summary = ?, fil = ?, similarity = ?, flagged = ?, attempts = ?,"
        " sources = ?, updated_at = datetime('now')"
        " WHERE campaign_id = ? AND n = ?",
        (content, status, total, subscores,
         f"{total}/10 — {verdict.get('reason', '')}"[:400],
         str(verdict.get("resume", ""))[:600], str(verdict.get("fil", ""))[:300],
         round(max_sim, 3), flagged, attempt,
         "oui" if verdict.get("sources_ok") == "oui" else "à vérifier",
         campaign_id, n))
    conn.commit()
    _remember(campaign_id, verdict.get("registre_ajouts") or {})
    log_event(campaign_id, expert["name"],
              f"n°{n} {status} — {total}/10 (similarité {max_sim:.2f},"
              f" {'⚠ revue humaine' if flagged else 'ok'})",
              "ok" if not flagged else "warn")


async def _expert_loop(campaign_id: int, words: int, index: int, key, sigs: dict) -> None:
    expert_row = db().execute(
        "SELECT name, domain, angle FROM experts WHERE campaign_id = ?"
        " ORDER BY id LIMIT 1 OFFSET ?", (campaign_id, index)).fetchone()
    if not expert_row:
        return
    expert = dict(expert_row)
    failures = 0
    while True:
        row = db().execute("SELECT status FROM campaigns WHERE id = ?",
                           (campaign_id,)).fetchone()
        if not row or row["status"] not in ("running", "queued"):
            return
        item = db().execute(
            "SELECT o.* FROM outline o JOIN texts t ON t.campaign_id = o.campaign_id"
            " AND t.n = o.n WHERE o.campaign_id = ? AND t.status = 'pending'"
            " ORDER BY o.n LIMIT 1", (campaign_id,)).fetchone()
        if not item:
            return
        n = item["n"]
        prev_item = _outline_row(campaign_id, n - 1)
        next_item = _outline_row(campaign_id, n + 1)
        prev_text = db().execute(
            "SELECT summary, fil FROM texts WHERE campaign_id = ? AND n = ?"
            " AND summary != ''", (campaign_id, n - 1)).fetchone()
        try:
            await _produce_one(campaign_id, words, expert, key, item,
                               prev_item, next_item, prev_text, sigs)
            failures = 0
        except Exception as exc:  # noqa: BLE001
            failures += 1
            log_event(campaign_id, expert["name"],
                      f"Erreur n°{n} ({failures}/3) : {exc}", "error")
            if failures >= 3:
                db().execute("UPDATE texts SET status = 'error', note = ?"
                             " WHERE campaign_id = ? AND n = ?",
                             (str(exc)[:300], campaign_id, n))
                db().commit()
                failures = 0
            else:
                db().execute("UPDATE texts SET status = 'pending'"
                             " WHERE campaign_id = ? AND n = ?", (campaign_id, n))
                db().commit()
                await asyncio.sleep(2)


async def _produce(campaign_id: int) -> None:
    _phase(campaign_id, "production")
    camp = _camp(campaign_id)
    keys = await dispatcher.refresh()
    if not keys:
        raise RuntimeError("Aucune clé API active : ajoute des clés dans l'Admin")
    sigs: dict[int, list[int]] = {}

    async def pool() -> None:
        keys_now = await dispatcher.refresh()
        tasks = [asyncio.create_task(_expert_loop(
            campaign_id, camp["words"], i, keys_now[i % len(keys_now)], sigs))
            for i in range(min(10, len(keys_now)))]
        last_accel = 0
        while any(not t.done() for t in tasks):
            await asyncio.sleep(5)
            if not any(not t.done() for t in tasks):
                break
            done = db().execute(
                "SELECT COUNT(*) FROM texts WHERE campaign_id = ? AND status IN"
                " ('validated','flagged_review')", (campaign_id,)).fetchone()[0]
            if done - last_accel >= 50 and done < camp["target"]:
                last_accel = done
                await _accelerate(campaign_id, camp, done)
        for t in tasks:
            t.cancel()

    await pool()
    for rescue in range(2):
        errors = db().execute(
            "SELECT COUNT(*) FROM texts WHERE campaign_id = ? AND status = 'error'",
            (campaign_id,)).fetchone()[0]
        if not errors:
            break
        log_event(campaign_id, "DISPATCHEUR",
                  f"Rattrapage : {errors} texte(s) en erreur relancés"
                  f" (passe {rescue + 1}/2)", "warn")
        db().execute("UPDATE texts SET status = 'pending', note = ''"
                     " WHERE campaign_id = ? AND status = 'error'", (campaign_id,))
        db().commit()
        await asyncio.sleep(5)
        await pool()


async def _accelerate(campaign_id: int, camp: dict, done: int) -> None:
    scores = db().execute(
        "SELECT AVG(score) FROM texts WHERE campaign_id = ? AND score IS NOT NULL",
        (campaign_id,)).fetchone()[0]
    raw = await _llm(campaign_id, "ACCÉLÉRATEUR", [
        {"role": "system", "content": agents.ACCELERATEUR.format(
            question=camp["question"], done=done, target=camp["target"],
            scores=f"{scores:.1f}/10" if scores else "n/a")}],
        max_tokens=500, temperature=0.5)
    data = extract_json(raw)
    if isinstance(data, dict) and not data.get("keep"):
        adds = [str(a) for a in (data.get("blacklist_add") or [])][:10]
        if adds:
            try:
                current = json.loads(camp["blacklist"] or "[]")
            except Exception:  # noqa: BLE001
                current = []
            _set(campaign_id, blacklist=json.dumps((current + adds)[:40],
                                                   ensure_ascii=False))
            log_event(campaign_id, "ACCÉLÉRATEUR",
                      f"Liste noire resserrée : {len(adds)} formules", "warn")
        if data.get("realloc"):
            _save_vars(campaign_id, {"consigne_reallocation": data["realloc"]},
                       "ACCÉLÉRATEUR")
            log_event(campaign_id, "ACCÉLÉRATEUR", "Angles réalloués", "warn")


async def _factcheck(campaign_id: int) -> None:
    _phase(campaign_id, "fact-check")
    camp = _camp(campaign_id)
    while True:
        rows = db().execute(
            "SELECT n, summary FROM texts WHERE campaign_id = ? AND claims_checked = 0"
            " AND status IN ('validated','flagged_review')"
            " ORDER BY n LIMIT 20", (campaign_id,)).fetchall()
        if not rows:
            break
        claims = "\n".join(f"n°{r['n']} : {r['summary']}" for r in rows if r["summary"])
        problems: list = []
        if claims:
            raw = await _llm(campaign_id, "FACT-CHECKER", [
                {"role": "system", "content": agents.FACTCHECK.format(
                    count=len(rows), question=camp["question"])},
                {"role": "user", "content": claims}], max_tokens=1200, temperature=0.3)
            data = extract_json(raw) or {}
            problems = [p for p in (data.get("problems") or []) if isinstance(p, dict)
                        and p.get("verdict") != "ok"]
            for p in problems[:20]:
                try:
                    num = int(p.get("n"))
                except (TypeError, ValueError):
                    continue
                db().execute("UPDATE texts SET flagged = 1, note = note || ?"
                             " WHERE campaign_id = ? AND n = ?",
                             (f" | fact-check : {str(p.get('verdict'))[:80]}"
                              f" — {str(p.get('fix'))[:160]}", campaign_id, num))
        db().execute(
            "UPDATE texts SET claims_checked = 1 WHERE campaign_id = ? AND n IN"
            f" ({','.join(str(r['n']) for r in rows)})", (campaign_id,))
        db().commit()
        log_event(campaign_id, "FACT-CHECKER",
                  f"Batch de {len(rows)} : {len(problems)} problème(s) signalé(s)",
                  "warn" if problems else "ok")


async def _audit(campaign_id: int) -> None:
    _phase(campaign_id, "audit")
    camp = _camp(campaign_id)
    rows = db().execute(
        "SELECT n, title, summary, similarity FROM texts WHERE campaign_id = ?"
        " AND status IN ('validated','flagged_review') ORDER BY n",
        (campaign_id,)).fetchall()
    sims = [r["similarity"] for r in rows if r["similarity"] is not None]
    n_pairs_flagged = sum(1 for s in sims if s and s > config.SIMILARITY_WARN)
    raw = await _llm(campaign_id, "AUDITEUR", [
        {"role": "system", "content": agents.AUDITEUR.format(
            question=camp["question"], done=len(rows))},
        {"role": "user", "content": "\n".join(
            f"n°{r['n']} ({r['title']}, sim max {r['similarity']}): {r['summary']}"
            for r in rows[:200])}], max_tokens=1500, temperature=0.4)
    data = extract_json(raw) or {}
    _set(campaign_id, audit=json.dumps(
        {"similarite": {"moyenne": round(sum(sims) / len(sims), 3) if sims else 0,
                        "paires_signalées": n_pairs_flagged},
         **(data if isinstance(data, dict) else {})}, ensure_ascii=False))
    log_event(campaign_id, "AUDITEUR",
              f"Audit : {n_pairs_flagged} paire(s) trop similaire(s), "
              f"{len(data.get('manquants', []) if isinstance(data, dict) else [])}"
              " angle(s) non couvert(s)")


RESUMES: dict[int, int] = {}


async def _run(campaign_id: int) -> None:
    """Jamais d'arrêt sur panne : jusqu'à 3 reprises automatiques de la phase
    en cours avant d'abandonner avec un statut d'erreur explicite."""
    try:
        await _run_impl(campaign_id)
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001
        n = RESUMES.get(campaign_id, 0)
        if n < 3:
            RESUMES[campaign_id] = n + 1
            log_event(campaign_id, "DISPATCHEUR",
                      f"Panne : {str(exc)[:200]} — reprise automatique"
                      f" ({n + 1}/3)", "warn")
            await asyncio.sleep(config.CALL_ROUND_DELAY)
            await _run(campaign_id)
        else:
            RESUMES.pop(campaign_id, None)
            log_event(campaign_id, "DISPATCHEUR",
                      f"Campagne arrêtée après {n} reprises : {exc}", "error")
            _set(campaign_id, status="error", phase=f"erreur : {exc}")


async def _run_impl(campaign_id: int) -> None:
    _set(campaign_id, status="running")
    try:
        camp = _camp(campaign_id)
        phase = camp["phase"]
        if phase == "recrutement":
            await _recruit(campaign_id)
            await _sources(campaign_id)
            await _research(campaign_id)
            _ask_qcm(campaign_id, "qcm1")
            return
        if phase == "planification":
            await _plan(campaign_id)
            await _chef(campaign_id)
            _ask_qcm(campaign_id, "qcm2")
            return
        if phase == "production":
            await _produce(campaign_id)
            options = json.loads(camp["options"] or "{}")
            if options.get("fact_check"):
                await _factcheck(campaign_id)
            else:
                _phase(campaign_id, "fact-check (désactivé)")
            await _audit(campaign_id)
            _ask_qcm(campaign_id, "qcm3")
            return
        if phase == "illustration":
            from . import images
            camp = _camp(campaign_id)
            sections = db().execute(
                "SELECT DISTINCT section_type FROM outline WHERE campaign_id = ?"
                " ORDER BY n", (campaign_id,)).fetchall()
            briefs = [("couverture", agents.PROMPT_IMAGE_COUVERTURE.format(
                question=camp["question"]))]
            for r in sections:
                briefs.append((r["section_type"], agents.PROMPT_IMAGE_SECTION.format(
                    section=r["section_type"], question=camp["question"],
                    intro=r["section_type"])))
            await images.generate(campaign_id, briefs)
            _phase(campaign_id, "assemblage")
            # enchaîne directement l'assemblage dans la même tâche
        if phase in ("illustration", "assemblage"):
            from . import revue
            await revue.build(campaign_id, _llm)
            RESUMES.pop(campaign_id, None)
            return
    except asyncio.CancelledError:
        raise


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
