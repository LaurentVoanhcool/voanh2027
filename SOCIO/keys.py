"""SOCIO — gouverneur RPM individuel par clé API.

Chaque clé a son propre rythme (table socio_keys). Le gouverneur retient
l'historique horodaté des appels par clé et bloque l'appel suivant tant que
la fenêtre glissante de 60 s n'a pas de libre : aucune clé ne peut dépasser
son RPM individuel, même quand toutes les autres tournent à fond.
"""
from __future__ import annotations

import asyncio
import time

from app.db import db

WINDOW_SECONDS = 60.0
DEFAULT_RPM = 12


def get_rpms() -> dict[int, int]:
    conn = db()
    rows = conn.execute("SELECT key_id, rpm FROM socio_keys").fetchall()
    rpms = {r["key_id"]: r["rpm"] for r in rows}
    for row in conn.execute(
        "SELECT id FROM api_keys WHERE active = 1"
    ).fetchall():
        rpms.setdefault(row["id"], DEFAULT_RPM)
    return rpms


def set_rpm(key_id: int, rpm: int) -> None:
    conn = db()
    rpm = max(1, min(int(rpm), 240))
    conn.execute(
        "INSERT INTO socio_keys(key_id, rpm) VALUES (?, ?)"
        " ON CONFLICT(key_id) DO UPDATE SET rpm = excluded.rpm",
        (key_id, rpm),
    )
    conn.commit()


class RpmGovernor:
    """Fenêtre glissante par clé : len(window) < rpm avant tout appel."""

    def __init__(self) -> None:
        self.windows: dict[int, list[float]] = {}
        self.lock = asyncio.Lock()

    def _prune(self, key_id: int, now: float) -> list[float]:
        window = self.windows.setdefault(key_id, [])
        while window and now - window[0] >= WINDOW_SECONDS:
            window.pop(0)
        return window

    async def slot(self, key_id: int, rpm: int) -> None:
        """Attend puis réserve un créneau pour cette clé."""
        while True:
            async with self.lock:
                now = time.time()
                window = self._prune(key_id, now)
                if len(window) < rpm:
                    window.append(now)
                    return
                wait = WINDOW_SECONDS - (now - window[0]) + 0.05
            await asyncio.sleep(min(wait, 5.0))

    async def penalize(self, key_id: int) -> None:
        """Après un 429 : on re-charge la fenêtre pour ralentir la clé."""
        async with self.lock:
            self.windows.setdefault(key_id, []).append(time.time())

    def snapshot(self) -> dict[int, dict]:
        rpms = get_rpms()
        now = time.time()
        out = {}
        for key_id, rpm in rpms.items():
            window = self.windows.get(key_id, [])
            used = len([t for t in window if now - t < WINDOW_SECONDS])
            out[key_id] = {"rpm": rpm, "used": used}
        return out


governor = RpmGovernor()
