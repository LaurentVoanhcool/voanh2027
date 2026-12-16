"""Assemblage du numéro de revue : ÉDITEUR EN CHEF + mise en page magazine."""
from __future__ import annotations

import json

from . import agents, config
from .db import db, log_event


def _sections(campaign_id: int, full: bool = False) -> dict[str, list[dict]]:
    sel = "t.content" if full else "t.summary"
    rows = db().execute(
        f"SELECT o.n, o.title, o.section_type, {sel} AS body, t.summary,"
        " t.expert, t.score, t.flagged"
        " FROM outline o JOIN texts t ON t.campaign_id = o.campaign_id AND t.n = o.n"
        " WHERE o.campaign_id = ? AND t.status IN ('validated','flagged_review')"
        " ORDER BY o.n", (campaign_id,)).fetchall()
    sections: dict[str, list[dict]] = {}
    for r in rows:
        sections.setdefault(r["section_type"] or "constat", []).append(dict(r))
    return sections


async def build(campaign_id: int, llm) -> None:
    camp = dict(db().execute("SELECT * FROM campaigns WHERE id = ?",
                             (campaign_id,)).fetchone())
    sections = _sections(campaign_id)
    done = sum(len(v) for v in sections.values())
    log_event(campaign_id, "ÉDITEUR EN CHEF",
              f"Assemblage du numéro : {done} articles, "
              f"{len(sections)} rubriques ({', '.join(sections)})")

    section_summary = "\n".join(
        f"- {stype} : {len(items)} articles (n° {', '.join(str(i['n']) for i in items[:8])}...)"
        for stype, items in sections.items())
    section_keys = list(sections)[:4] or config.SECTION_TYPES[:2]
    variables = dict(db().execute(
        "SELECT name, value FROM variables WHERE campaign_id = ?",
        (campaign_id,)).fetchall())
    raw = await llm(campaign_id, "ÉDITEUR EN CHEF", [
        {"role": "system", "content": agents.EDITEUR.format(
            question=camp["question"], done=done, sections=section_summary,
            format_livre=variables.get("format_livre", "Dossier de revue"),
            titre_choice=variables.get("titre_choice",
                                       "au choix de l'éditeur"),
            research=(camp.get("research") or "")[:3000],
            section_1=section_keys[0], section_2=section_keys[1])}],
        max_tokens=1800, temperature=0.7)
    from .dispatcher import extract_json
    data = extract_json(raw) or {}
    if not isinstance(data, dict):
        data = {}

    db().execute(
        "UPDATE campaigns SET titre_revue = ?, edito = ?, status = 'done',"
        " phase = 'terminée', finished_at = datetime('now') WHERE id = ?",
        (str(data.get("titre_revue", "Numéro SOCIOV1"))[:200],
         json.dumps({"edito": data.get("edito", ""),
                     "une": data.get("une", ""),
                     "intros": data.get("sections_intro", {})},
                    ensure_ascii=False),
         campaign_id))
    db().commit()
    log_event(campaign_id, "ÉDITEUR EN CHEF",
              f"Numéro publié : « {data.get('titre_revue', 'SOCIOV1')} »", "ok")


def sources_for(campaign_id: int, limit: int = 40) -> list[dict]:
    rows = db().execute(
        "SELECT kind, title, url FROM sources WHERE campaign_id = ?"
        " AND title != '' ORDER BY kind, id", (campaign_id,)).fetchall()
    out, seen = [], set()
    for r in rows:
        key = (r["url"] or r["title"]).lower()
        if key in seen:
            continue
        seen.add(key)
        out.append({"kind": r["kind"], "title": r["title"][:160],
                    "url": r["url"]})
        if len(out) >= limit:
            break
    return out


def view(campaign_id: int) -> dict | None:
    camp_row = db().execute("SELECT * FROM campaigns WHERE id = ?",
                            (campaign_id,)).fetchone()
    if not camp_row:
        return None
    camp = dict(camp_row)
    sections = _sections(campaign_id, full=True)
    try:
        edito_data = json.loads(camp["edito"] or "{}")
    except Exception:  # noqa: BLE001
        edito_data = {}
    from . import images
    return {"camp": camp, "sections": sections,
            "edito": edito_data.get("edito", ""),
            "une": edito_data.get("une", ""),
            "intros": edito_data.get("intros", {}),
            "imgs": images.for_campaign(campaign_id),
            "sources": sources_for(campaign_id)}
