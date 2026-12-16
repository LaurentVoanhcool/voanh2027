"""Assemblage du numéro de revue par l'ÉDITEUR EN CHEF."""
from __future__ import annotations

import json

from . import agents, config
from .db import db, log_event


def _sections(campaign_id: int) -> dict[str, list[dict]]:
    rows = db().execute(
        "SELECT o.n, o.title, o.section_type, t.summary, t.expert, t.score"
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
    raw = await llm(campaign_id, "ÉDITEUR EN CHEF", [
        {"role": "system", "content": agents.EDITEUR.format(
            question=camp["question"], done=done, sections=section_summary,
            section_1=section_keys[0], section_2=section_keys[1])}],
        max_tokens=1500, temperature=0.7)
    from .dispatcher import extract_json
    data = extract_json(raw) or {}
    if not isinstance(data, dict):
        data = {}

    variables = dict(db().execute(
        "SELECT name, value FROM variables WHERE campaign_id = ?",
        (campaign_id,)).fetchall())
    if variables.get("titre_choice") and "proposé par l'éditeur" not in variables["titre_choice"]:
        data["titre_revue"] = f"{variables['titre_choice']} — {data.get('titre_revue', '')}"

    db().execute(
        "UPDATE campaigns SET titre_revue = ?, edito = ?, status = 'done',"
        " phase = 'terminée', finished_at = datetime('now') WHERE id = ?",
        (str(data.get("titre_revue", "Numéro SOCIOV1"))[:200],
         json.dumps({"edito": data.get("edito", ""),
                     "intros": data.get("sections_intro", {})},
                    ensure_ascii=False),
         campaign_id))
    db().commit()
    log_event(campaign_id, "ÉDITEUR EN CHEF",
              f"Numéro publié : « {data.get('titre_revue', 'SOCIOV1')} »", "ok")


def view(campaign_id: int) -> dict | None:
    camp = db().execute("SELECT * FROM campaigns WHERE id = ?",
                        (campaign_id,)).fetchone()
    if not camp:
        return None
    sections = _sections(campaign_id)
    try:
        edito_data = json.loads(camp["edito"] or "{}")
    except Exception:  # noqa: BLE001
        edito_data = {}
    return {"camp": dict(camp), "sections": sections,
            "edito": edito_data.get("edito", ""),
            "intros": edito_data.get("intros", {})}
