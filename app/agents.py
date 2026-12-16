"""Multi-agent : patterns (débat, pipeline, jury, parallèle, pipeline VOANH).

Le pipeline VOANH reprend le flux des sources PHP de Laurent Voanh :
PLANIFICATEUR → SUPERVISEUR → DISPATCHEUR → ouvriers parallèles
→ SYNTHÉTISEUR → VÉRIFICATEUR → ACCÉLÉRATEUR (passes hyper_boost).
"""
from __future__ import annotations

import asyncio
import json

from . import config
from .db import db
from .dispatcher import dispatcher

WORKER_ROLES = ["Analyste", "Rédacteur", "Critique", "Synthétiseur"]


async def run_pattern(user_id: int, drawer_id: int, task: str, pattern: str,
                      preset_config: dict | None = None) -> dict:
    conn = db()
    cfg = preset_config or {}
    agents = conn.execute(
        "SELECT * FROM agents WHERE user_id = ? AND active = 1 ORDER BY id",
        (user_id,),
    ).fetchall()
    personas = [dict(a) for a in agents]

    if pattern == "debate":
        return await _debate(task, personas, user_id)
    if pattern == "pipeline":
        return await _pipeline(task, personas, user_id)
    if pattern == "jury":
        return await _jury(task, personas, user_id)
    if pattern == "parallel":
        return await _parallel(task, personas, user_id)
    if pattern == "voanh":
        return await _voanh(task, cfg, user_id)
    return await _single(task, personas, user_id)


async def _single(task: str, personas: list[dict], user_id: int) -> dict:
    name = personas[0]["name"] if personas else "VOANH"
    text = await dispatcher.chat(
        [{"role": "system", "content": f"Tu es {name}, agent expert."} if personas else
         {"role": "system", "content": "Tu es un assistant expert."},
         {"role": "user", "content": task}],
        user_id=user_id, model=(personas[0].get("model") if personas else None),
    )
    return {"pattern": "single", "steps": [{"agent": name, "output": text}]}


async def _debate(task: str, personas: list[dict], user_id: int) -> dict:
    if len(personas) < 2:
        personas = [{"name": "Thésard", "persona": "défend une position"},
                    {"name": "Antagoniste", "persona": "contre-argumente"}]
    rounds = []
    context = task
    for persona in personas[:4]:
        out = await dispatcher.chat([
            {"role": "system", "content": f"Tu es {persona['name']}, {persona.get('persona') or 'expert'}."
             " Réponds brièvement (120 mots max) en construisant sur les arguments précédents."},
            {"role": "user", "content": context},
        ], max_tokens=400, user_id=user_id, model=persona.get("model") or None)
        rounds.append({"agent": persona["name"], "output": out})
        context += f"\n\n{persona['name']} : {out}"
    synth = await dispatcher.chat([
        {"role": "system", "content": "Tu synthétises un débat en une réponse finale"
         " claire, en retenant le meilleur des arguments."},
        {"role": "user", "content": context},
    ], max_tokens=800, user_id=user_id)
    rounds.append({"agent": "Synthèse", "output": synth})
    return {"pattern": "debate", "steps": rounds}


async def _pipeline(task: str, personas: list[dict], user_id: int) -> dict:
    stages = personas[:3] or [
        {"name": "Rédacteur", "persona": "produit un premier jet"},
        {"name": "Critique", "persona": "relève les faiblesses"},
        {"name": "Correcteur", "persona": "produit la version finale"},
    ]
    current = task
    steps = []
    for stage in stages:
        out = await dispatcher.chat([
            {"role": "system", "content": f"Tu es {stage['name']} : {stage.get('persona') or stage['name']}."},
            {"role": "user", "content": current},
        ], max_tokens=1200, user_id=user_id, model=stage.get("model") or None)
        steps.append({"agent": stage["name"], "output": out})
        current = out
    return {"pattern": "pipeline", "steps": steps, "final": current}


async def _jury(task: str, personas: list[dict], user_id: int) -> dict:
    workers = personas[:4] or [{"name": f"Juré {i+1}", "persona": "évalue"} for i in range(3)]
    drafts = await asyncio.gather(*[
        dispatcher.chat([
            {"role": "system", "content": f"Tu es {w['name']}. Propose ta meilleure réponse."},
            {"role": "user", "content": task},
        ], max_tokens=900, user_id=user_id, model=w.get("model") or None) for w in workers
    ])
    ballots = "\n\n".join(f"--- Proposition {w['name']} ---\n{d}"
                          for w, d in zip(workers, drafts))
    verdict = await dispatcher.chat([
        {"role": "system", "content": "Tu es le président du jury. Compare les propositions,"
         " note-les, puis produis la réponse finale fusionnant les meilleures."},
        {"role": "user", "content": f"Tâche : {task}\n\n{ballots}"},
    ], max_tokens=1200, user_id=user_id)
    steps = [{"agent": w["name"], "output": d} for w, d in zip(workers, drafts)]
    steps.append({"agent": "Jury", "output": verdict})
    return {"pattern": "jury", "steps": steps, "final": verdict}


async def _parallel(task: str, personas: list[dict], user_id: int) -> dict:
    workers = personas[:6] or [{"name": f"Agent {i+1}", "persona": ""} for i in range(4)]
    outs = await asyncio.gather(*[
        dispatcher.chat([
            {"role": "system", "content": f"Tu es {w['name']}. {w.get('persona') or ''}"},
            {"role": "user", "content": task},
        ], max_tokens=800, user_id=user_id, model=w.get("model") or None) for w in workers
    ], return_exceptions=True)
    steps = []
    for w, o in zip(workers, outs):
        steps.append({"agent": w["name"],
                      "output": o if isinstance(o, str) else f"Erreur : {o}"})
    return {"pattern": "parallel", "steps": steps}


async def _voanh(task: str, cfg: dict, user_id: int) -> dict:
    """Pipeline VOANH complet issu des sources PHP (indexV2 / pipeline multi-agents)."""
    conn = db()
    block_size = cfg.get("block_size") or config.get_int_setting(conn, "block_size", 1500)
    max_workers = cfg.get("max_workers") or config.get_int_setting(conn, "max_workers", 5)
    boost = cfg.get("hyper_boost_passes") or config.get_int_setting(conn, "hyper_boost_passes", 2)
    score_threshold = cfg.get("score_threshold") or config.get_int_setting(conn, "score_threshold", 7)

    steps = []

    plan = await dispatcher.chat([
        {"role": "system", "content": "Tu es le PLANIFICATEUR. Découpe la tâche en blocs"
         " numérotés et indépendants. Réponds en JSON : [{\"id\":1,\"block\":\"...\"}]"},
        {"role": "user", "content": task},
    ], max_tokens=900)
    steps.append({"agent": "PLANIFICATEUR", "output": plan})
    try:
        s, e = plan.find("["), plan.rfind("]")
        blocks = json.loads(plan[s:e + 1])
    except (ValueError, TypeError):
        blocks = [{"id": 1, "block": task}]

    supervisor_notes = ""
    best_blocks: dict[int, str] = {}
    scores: dict[int, int] = {}

    for block in blocks[:8]:
        bid, btext = block.get("id", 0), block.get("block", "")
        workers = await asyncio.gather(*[
            dispatcher.chat([
                {"role": "system", "content": f"Tu es l'ouvrier {role}. Écris le bloc demandé"
                 f" (max {block_size} caractères). {supervisor_notes}"},
                {"role": "user", "content": btext},
            ], max_tokens=1000, user_id=user_id) for role in WORKER_ROLES[:max(2, min(4, max_workers))]
        ], return_exceptions=True)
        candidates = [w for w in workers if isinstance(w, str)]

        synth = await dispatcher.chat([
            {"role": "system", "content": "Tu es le SYNTHÉTISEUR : fusionne les versions"
             " ouvrières en un seul texte optimal."},
            {"role": "user", "content": f"Bloc : {btext}\n\n" + "\n---\n".join(candidates)},
        ], max_tokens=1000)

        check = await dispatcher.chat([
            {"role": "system", "content": "Tu es le VÉRIFICATEUR. Note la qualité de 0 à 10"
             " et réponds EXACTEMENT : SCORE: <n>\nCOMMENTAIRE: <une phrase>"},
            {"role": "user", "content": synth},
        ], max_tokens=120, user_id=user_id)
        score = 5
        try:
            for line in check.splitlines():
                if line.upper().startswith("SCORE"):
                    score = int("".join(ch for ch in line if ch.isdigit())[:2] or 5)
        except ValueError:
            pass
        scores[bid] = score
        best_blocks[bid] = synth
        steps.append({"agent": f"OUVRIERS→SYNTH {bid}", "output": synth,
                      "score": score, "check": check})

    final = "\n\n".join(best_blocks[b] for b in sorted(best_blocks))

    for i in range(int(boost)):
        accel = await dispatcher.chat([
            {"role": "system", "content": f"Tu es l'ACCÉLÉRATEUR (passe {i+1}/{int(boost)})."
             " Améliore densité, style et précision sans perdre d'information."},
            {"role": "user", "content": final},
        ], max_tokens=1500, user_id=user_id)
        final = accel
        steps.append({"agent": f"ACCÉLÉRATEUR {i+1}", "output": accel})

    avg = round(sum(scores.values()) / len(scores), 1) if scores else None
    return {"pattern": "voanh", "steps": steps, "final": final,
            "avg_score": avg, "threshold": score_threshold}


async def propose_agents(user_id: int, need: str) -> list[dict]:
    """L'IA propose 2 à 4 agents (maître + sous-agents) adaptés au besoin."""
    raw = await dispatcher.chat([
        {"role": "system", "content": "Tu conçois des escadrilles d'agents. Réponds "
         'UNIQUEMENT en JSON : {"agents": [{"name": "...", "role": "master|worker|critic",'
         ' "persona": "description courte du rôle et du style", "model": null}]} — 2 à 4 agents.'},
        {"role": "user", "content": f"Besoin : {need}"},
    ], max_tokens=500, user_id=user_id)
    try:
        s, e = raw.find("{"), raw.rfind("}")
        data = json.loads(raw[s:e + 1])
        agents_list = [a for a in data.get("agents", []) if isinstance(a, dict)]
    except (ValueError, TypeError):
        return []
    conn = db()
    created = []
    for a in agents_list[:6]:
        cur = conn.execute(
            "INSERT INTO agents(user_id, name, role, persona, model)"
            " VALUES (?, ?, ?, ?, ?)",
            (user_id, a.get("name", "Agent"), a.get("role", "worker"),
             a.get("persona", ""), a.get("model")),
        )
        created.append({"id": cur.lastrowid, **a})
    conn.commit()
    return created
