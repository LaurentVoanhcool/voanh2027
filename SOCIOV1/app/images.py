"""Génération d'images via Agnes (endpoint images/generations, b64_json).

Règles : bascule sur une autre clé à chaque échec, plusieurs rounds si toutes
échouent, échec final silencieux — une image manquante ne bloque jamais le numéro.
Les chemins stockés sont relatifs à MEDIA_DIR (ex. images/camp3/x.png),
servis par le mount /media.
"""
from __future__ import annotations

import base64
import asyncio
import time
import uuid
from pathlib import Path

import httpx

from . import config
from .db import db, log_event
from .dispatcher import dispatcher


def _normalize(path: str) -> str:
    """Compat anciennes lignes : 'media/images/…' -> 'images/…'."""
    return path[len("media/"):] if path.startswith("media/") else path


async def _one_image(http: httpx.AsyncClient, key, prompt: str) -> bytes | None:
    resp = await http.post(
        f"{config.AGNES_BASE}/images/generations",
        json={"model": config.IMAGE_MODEL, "prompt": prompt[:1000],
              "n": 1, "size": "1024x1024", "response_format": "b64_json"},
        headers={"Authorization": f"Bearer {key.api_key}"})
    if resp.status_code == 429:
        await asyncio.sleep(5)
        return None
    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code} : {(resp.text or '')[:150]}")
    b64 = (resp.json().get("data") or [{}])[0].get("b64_json", "")
    return base64.b64decode(b64) if b64 else None


async def generate(campaign_id: int, briefs: list[tuple[str, str]]) -> int:
    """briefs = [(section, prompt_image), ...]. Retourne le nombre d'images créées."""
    keys = await dispatcher.refresh()
    if not keys:
        log_event(campaign_id, "ILLUSTRATEUR", "Aucune clé API : images ignorées", "warn")
        return 0
    out_dir = Path(config.MEDIA_DIR) / "images" / f"camp{campaign_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    conn = db()
    n = 0
    async with httpx.AsyncClient(timeout=120.0) as http:
        for section, prompt in briefs:
            png = None
            for round_i in range(config.IMAGE_ROUNDS):
                if round_i:
                    await asyncio.sleep(config.CALL_ROUND_DELAY)
                for offset in range(len(keys)):
                    key = keys[(n + offset) % len(keys)]
                    try:
                        png = await _one_image(http, key, prompt)
                        break
                    except Exception as exc:  # noqa: BLE001 — clé suivante
                        log_event(campaign_id, "ILLUSTRATEUR",
                                  f"Clé {key.label or key.key_id} en échec pour"
                                  f" « {section} » : {str(exc)[:100]}", "warn")
                if png:
                    break
            if png:
                name = f"{section}_{int(time.time())}_{uuid.uuid4().hex[:6]}.png"
                (out_dir / name).write_bytes(png)
                rel = f"images/camp{campaign_id}/{name}"
                conn.execute(
                    "INSERT INTO images(campaign_id, section, path, prompt)"
                    " VALUES (?, ?, ?, ?)",
                    (campaign_id, section, rel, prompt[:300]))
                conn.commit()
                n += 1
                log_event(campaign_id, "ILLUSTRATEUR",
                          f"Image générée pour « {section} »")
            else:
                log_event(campaign_id, "ILLUSTRATEUR",
                          f"Image « {section} » indisponible après"
                          f" {config.IMAGE_ROUNDS} rounds", "warn")
    return n


def for_campaign(campaign_id: int) -> dict[str, str]:
    """section -> chemin relatif (servi sous /media/)."""
    rows = db().execute(
        "SELECT section, path FROM images WHERE campaign_id = ? ORDER BY id",
        (campaign_id,)).fetchall()
    out: dict[str, str] = {}
    for r in rows:
        out.setdefault(r["section"], _normalize(r["path"]))
    return out
