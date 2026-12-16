"""Mémoire par tiroir : résumé glissant, leçons, auto-apprentissage.

Objectif : que l'IA réponde de mieux en mieux — la mémoire réinjecte les
préférences et patterns gagnants dans les prompts des sessions suivantes.
"""
from __future__ import annotations

import json

from . import config
from .db import db
from .dispatcher import dispatcher


def build_context(drawer_id: int, user_id: int) -> list[dict]:
    """Construit le contexte optimisé : profil + résumé + leçons + derniers messages."""
    conn = db()
    drawer = conn.execute(
        "SELECT * FROM drawers WHERE id = ? AND user_id = ?", (drawer_id, user_id)
    ).fetchone()
    if not drawer:
        raise ValueError("Tiroir introuvable")
    user = conn.execute("SELECT username, profile_json FROM users WHERE id = ?",
                        (user_id,)).fetchone()

    system_parts = [
        "Tu es l'IA de VOANH 2027, plateforme multi-agent futuriste créée par Laurent Voanh.",
        "Réponds en français, de façon structurée et utile.",
    ]
    if drawer["persona"]:
        system_parts.append("Ta persona pour ce tiroir : " + drawer["persona"])
    if user and user["profile_json"] and user["profile_json"] != "{}":
        system_parts.append("Profil utilisateur : " + user["profile_json"])
    if drawer["description"]:
        system_parts.append("Sujet du tiroir : " + drawer["description"])
    if drawer["summary"]:
        system_parts.append("Résumé de la conversation (mémoire glissante) : " + drawer["summary"])

    try:
        lessons = json.loads(drawer["lessons_json"] or "[]")
    except ValueError:
        lessons = []
    if lessons:
        system_parts.append("Leçons apprises (à respecter) :\n- " + "\n- ".join(lessons))

    limit = config.get_int_setting(conn, "context_max_chars", 800)
    recent = conn.execute(
        "SELECT role, content FROM messages WHERE drawer_id = ? AND kind = 'text'"
        " ORDER BY id DESC LIMIT ?", (drawer_id, 12),
    ).fetchall()
    history = []
    total = 0
    for row in reversed(recent):
        history.append({"role": row["role"], "content": row["content"][:limit]})
        total += min(len(row["content"]), limit)
    if total > config.get_int_setting(conn, "memory_chars", 1200) * 4:
        history = history[-6:]
    return [{"role": "system", "content": "\n\n".join(system_parts)}] + history


async def maybe_summarize(drawer_id: int) -> None:
    conn = db()
    count = conn.execute(
        "SELECT COUNT(*) FROM messages WHERE drawer_id = ?", (drawer_id,)
    ).fetchone()[0]
    every = config.get_int_setting(conn, "summarize_every", 12)
    if count == 0 or count % every != 0:
        return
    rows = conn.execute(
        "SELECT role, content FROM messages WHERE drawer_id = ? ORDER BY id DESC LIMIT 24",
        (drawer_id,),
    ).fetchall()
    transcript = "\n".join(f"{r['role']}: {r['content'][:600]}" for r in reversed(rows))
    old = conn.execute("SELECT summary FROM drawers WHERE id = ?", (drawer_id,)).fetchone()
    prompt = [
        {"role": "system", "content": "Tu résumes des conversations pour une mémoire"
         " glissante. Fais un résumé dense, factuel, avec les préférences et décisions"
         " de l'utilisateur. Maximum 200 mots."},
        {"role": "user", "content": f"Résumé précédent :\n{old['summary'] if old else ''}\n\n"
         f"Messages récents :\n{transcript}"},
    ]
    drawer_user = conn.execute("SELECT user_id FROM drawers WHERE id = ?", (drawer_id,)).fetchone()
    summary = await dispatcher.chat(prompt, max_tokens=500,
                                    user_id=drawer_user["user_id"] if drawer_user else None)
    conn.execute("UPDATE drawers SET summary = ? WHERE id = ?", (summary, drawer_id))
    conn.commit()


async def extract_lessons(drawer_id: int, user_id: int) -> list[str]:
    """Boucle d'auto-apprentissage : extrait des leçons de la conversation."""
    conn = db()
    rows = conn.execute(
        "SELECT role, content FROM messages WHERE drawer_id = ? ORDER BY id DESC LIMIT 16",
        (drawer_id,),
    ).fetchall()
    transcript = "\n".join(f"{r['role']}: {r['content'][:500]}" for r in reversed(rows))
    prompt = [
        {"role": "system", "content": "Tu extrais des leçons durables pour mieux servir"
         " cet utilisateur (préférences, corrections, style voulu, erreurs à éviter)."
         ' Réponds UNIQUEMENT par un tableau JSON de courtes phrases, ex :'
         ' ["Préférer les réponses en listes", "Ton sobre"]'},
        {"role": "user", "content": transcript},
    ]
    raw = await dispatcher.chat(prompt, max_tokens=400, user_id=user_id)
    try:
        start, end = raw.find("["), raw.rfind("]")
        lessons = json.loads(raw[start:end + 1]) if start >= 0 else []
    except ValueError:
        lessons = []
    drawer = conn.execute("SELECT lessons_json FROM drawers WHERE id = ?",
                          (drawer_id,)).fetchone()
    existing = []
    if drawer:
        try:
            existing = json.loads(drawer["lessons_json"] or "[]")
        except ValueError:
            pass
    merged = list(dict.fromkeys(existing + [l for l in lessons if isinstance(l, str)]))[-20:]
    conn.execute("UPDATE drawers SET lessons_json = ? WHERE id = ?",
                 (json.dumps(merged, ensure_ascii=False), drawer_id))
    for lesson in lessons:
        if isinstance(lesson, str) and lesson not in existing:
            conn.execute(
                "INSERT INTO evolution_log(user_id, kind, content) VALUES (?, 'lesson', ?)",
                (user_id, lesson),
            )
    conn.commit()
    return merged
