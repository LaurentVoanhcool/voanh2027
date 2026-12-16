"""Blocs réutilisables : templates à {{variables}}, rendu, tests, versioning."""
from __future__ import annotations

import re

from .db import db

VAR_RE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")


def extract_variables(template: str) -> list[str]:
    seen: list[str] = []
    for m in VAR_RE.finditer(template):
        if m.group(1) not in seen:
            seen.append(m.group(1))
    return seen


def render(template: str, values: dict | None = None) -> str:
    def sub(match: re.Match) -> str:
        key = match.group(1)
        if values and key in values:
            return str(values[key])
        return f"[{key}]"

    return VAR_RE.sub(sub, template)


def validate(template: str) -> dict:
    """Test automatique : variables détectées + rendu à vide sans erreur."""
    variables = extract_variables(template)
    rendered = render(template, {})
    return {
        "ok": True,
        "variables": variables,
        "render_length": len(rendered),
        "unfilled": rendered.count("[") ,
    }


def create(user_id: int, name: str, lang: str, template: str) -> dict:
    conn = db()
    variables = extract_variables(template)
    cur = conn.execute(
        "INSERT INTO blocks(user_id, name, lang, template, variables_json)"
        " VALUES (?, ?, ?, ?, ?)",
        (user_id, name, lang, template, str(variables)),
    )
    conn.commit()
    return {"id": cur.lastrowid, "variables": variables}


def fill_and_save(user_id: int, block_id: int, values: dict) -> str:
    """L'IA ou l'utilisateur ne remplit que les variables — le bloc reste fiable."""
    row = db().execute("SELECT template FROM blocks WHERE id = ? AND user_id = ?",
                       (block_id, user_id)).fetchone()
    if not row:
        raise ValueError("Bloc introuvable")
    return render(row["template"], values)
