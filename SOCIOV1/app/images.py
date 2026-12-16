"""Génération d'images via Agnes (endpoint images/generations, b64_json).

Échecs silencieux : une image manquante ne bloque jamais le numéro.
"""
from __future__ import annotations

import base64
import time
import uuid
from pathlib import Path

import httpx

from . import config
from .db import db, log_event
from .dispatcher import dispatcher


async def generate(campaign_id: int, briefs: list[tuple[str, str]]) -> int:
    """briefs = [(section, prompt_image), ...]. Retourne le nombre d'images créées."""
    keys = await dispatcher.refresh()
    if not keys:
        return 0
    out_dir = Path(config.MEDIA_DIR) / "images" / f"camp{campaign_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    conn = db()
    n = 0
    async with httpx.AsyncClient(timeout=120.0) as http:
        for section, prompt in briefs:
            for offset in range(len(keys)):
                key = keys[(n + offset) % len(keys)]
                try:
                    resp = await http.post(
                        f"{config.AGNES_BASE}/images/generations",
                        json={"model": config.IMAGE_MODEL, "prompt": prompt[:1000],
                              "n": 1, "size": "1024x1024", "response_format": "b64_json"},
                        headers={"Authorization": f"Bearer {key.api_key}"})
                    if resp.status_code >= 400:
                        raise RuntimeError(f"HTTP {resp.status_code}")
                    data = resp.json()
                    b64 = (data.get("data") or [{}])[0].get("b64_json", "")
                    if not b64:
                        continue
                    name = f"{section}_{int(time.time())}_{uuid.uuid4().hex[:6]}.png"
                    (out_dir / name).write_bytes(base64.b64decode(b64))
                    rel = f"media/images/camp{campaign_id}/{name}"
                    conn.execute(
                        "INSERT INTO images(campaign_id, section, path, prompt)"
                        " VALUES (?, ?, ?, ?)",
                        (campaign_id, section, rel, prompt[:300]))
                    conn.commit()
                    n += 1
                    log_event(campaign_id, "ILLUSTRATEUR",
                              f"Image générée pour « {section} »")
                    break
                except Exception as exc:  # noqa: BLE001 — clé suivante
                    if offset == len(keys) - 1:
                        log_event(campaign_id, "ILLUSTRATEUR",
                                  f"Image « {section} » indisponible : {str(exc)[:120]}",
                                  "warn")
    return n


def for_campaign(campaign_id: int) -> dict[str, str]:
    """section -> chemin relatif de la première image de la section."""
    rows = db().execute(
        "SELECT section, path FROM images WHERE campaign_id = ? ORDER BY id",
        (campaign_id,)).fetchall()
    out: dict[str, str] = {}
    for r in rows:
        out.setdefault(r["section"], r["path"])
    return out
