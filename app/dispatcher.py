"""Client Agnes AI (compatible OpenAI) — issu du protocole des sources ArtForge.

POST {base}/chat/completions      {model, messages, max_tokens, temperature}
POST {base}/images/generations    {model, prompt, size, n, response_format: b64_json}
"""
from __future__ import annotations

import asyncio
import base64
import json
import time
from dataclasses import dataclass, field

import httpx

from . import config
from .db import db


@dataclass
class KeyState:
    key_id: int
    api_key: str
    user_id: int | None = None
    label: str = ""
    in_flight: int = 0
    fail_streak: int = 0
    quarantined_until: float = 0.0
    window_requests: list = field(default_factory=list)


class Dispatcher:
    """Agent maître : dispatch intelligent des requêtes sur le pool de clés.

    Clés privées (user_id = propriétaire) + clés partagées (user_id = NULL,
    ajoutées par l'Admin). Chaque requête n'utilise que les clés de
    l'utilisateur courant et les clés partagées.
    """

    def __init__(self) -> None:
        self.states: dict[int, KeyState] = {}
        self.lock = asyncio.Lock()
        self.client: httpx.AsyncClient | None = None

    async def _http(self) -> httpx.AsyncClient:
        if self.client is None or self.client.is_closed:
            self.client = httpx.AsyncClient(timeout=config.IMAGE_TIMEOUT)
        return self.client

    async def refresh_keys(self) -> None:
        rows = db().execute(
            "SELECT id, api_key, label, user_id FROM api_keys WHERE active = 1 ORDER BY id"
        ).fetchall()
        async with self.lock:
            existing = {r["id"] for r in rows}
            for kid in list(self.states):
                if kid not in existing:
                    del self.states[kid]
            for r in rows:
                if r["id"] not in self.states:
                    self.states[r["id"]] = KeyState(
                        r["id"], r["api_key"], r["user_id"], r["label"] or ""
                    )

    def _available(self, state: KeyState) -> bool:
        return state.quarantined_until <= time.time()

    async def _pick(self, n: int = 1, user_id: int | None = None) -> list[KeyState]:
        await self.refresh_keys()
        now = time.time()
        async with self.lock:
            candidates = [
                s for s in self.states.values()
                if self._available(s)
                and (user_id is None or s.user_id in (user_id, None))
            ]
            candidates.sort(key=lambda s: (s.in_flight, len(
                [t for t in s.window_requests if now - t < config.RPM_WINDOW_SECONDS]
            ), s.fail_streak))
            return candidates[:n]

    def _log(self, state: KeyState | None, kind: str, model: str, ok: bool,
             latency_ms: int, tokens: int, error: str | None) -> None:
        db().execute(
            "INSERT INTO request_log(key_id, kind, model, ok, latency_ms, tokens, error)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (state.key_id if state else None, kind, model, 1 if ok else 0,
             latency_ms, tokens, error),
        )
        if state:
            db().execute(
                "INSERT INTO key_stats(key_id, requests_total, requests_ok, requests_fail,"
                " tokens_total, images_total, fail_streak, last_used)"
                " VALUES (?, 1, ?, ?, ?, ?, ?, datetime('now'))"
                " ON CONFLICT(key_id) DO UPDATE SET"
                " requests_total = requests_total + 1,"
                " requests_ok = requests_ok + excluded.requests_ok,"
                " requests_fail = requests_fail + excluded.requests_fail,"
                " tokens_total = tokens_total + excluded.tokens_total,"
                " images_total = images_total + excluded.images_total,"
                " fail_streak = excluded.fail_streak,"
                " last_used = datetime('now')",
                (state.key_id, 1 if ok else 0, 0 if ok else 1, tokens,
                 1 if kind == "image" and ok else 0, 0 if ok else state.fail_streak + 1),
            )
            db().commit()

    async def _execute(self, state: KeyState, kind: str, payload: dict,
                       url: str, timeout: float) -> dict:
        if state.in_flight >= config.MAX_PARALLEL_PER_KEY:
            raise RuntimeError("Clé saturée")
        state.in_flight += 1
        state.window_requests.append(time.time())
        t0 = time.time()
        http = await self._http()
        try:
            resp = await http.post(
                url,
                json=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {state.api_key}",
                },
                timeout=timeout,
            )
            latency = int((time.time() - t0) * 1000)
            if resp.status_code in (429, 500, 502, 503):
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
            resp.raise_for_status()
            data = resp.json()
            tokens = 0
            if isinstance(data, dict) and isinstance(data.get("usage"), dict):
                tokens = int(data["usage"].get("total_tokens") or 0)
            state.fail_streak = 0
            self._log(state, kind, payload.get("model", ""), True, latency, tokens, None)
            return data
        except Exception as exc:  # noqa: BLE001
            latency = int((time.time() - t0) * 1000)
            state.fail_streak += 1
            error = str(exc)[:300]
            self._log(state, kind, payload.get("model", ""), False, latency, 0, error)
            if state.fail_streak >= config.MAX_FAIL_BEFORE_QUARANTINE:
                state.quarantined_until = time.time() + config.RPM_WINDOW_SECONDS * 5
                state.fail_streak = 0
            raise
        finally:
            state.in_flight -= 1

    async def _attempt_all(self, kind: str, build_payload, url: str,
                           timeout: float, user_id: int | None = None) -> dict:
        await self.refresh_keys()
        if not self.states:
            raise RuntimeError(
                "Aucune clé Agnes active — collez vos clés (une par ligne) dans le "
                "formulaire ou dans Dashboard → Mes clés API."
            )
        errors: list[str] = []
        tried: set[int] = set()
        for _ in range(config.MAX_QUEUE_ATTEMPTS):
            candidates = await self._pick(len(self.states) or 1, user_id)
            progressed = False
            for state in candidates:
                if state.key_id in tried:
                    continue
                tried.add(state.key_id)
                progressed = True
                try:
                    return await self._execute(
                        state, kind, build_payload(), url, timeout
                    )
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"Clé {state.key_id}: {exc}")
            if not progressed:
                break
        raise RuntimeError("Toutes les clés ont échoué — " + " | ".join(errors[-3:]))

    # ---------------- API publique ----------------

    async def chat(self, messages: list[dict], model: str | None = None,
                   max_tokens: int = 2000, temperature: float = 0.7,
                   user_id: int | None = None,
                   max_continuations: int = 3) -> str:
        """Chat avec continuation automatique : si la réponse est coupée par la
        fenêtre max de tokens (finish_reason='length'), on demande la suite
        jusqu'à max_continuations fois et on recolle les morceaux."""
        models = [model] if model else [config.AGNES_TEXT_MODEL,
                                        config.AGNES_TEXT_MODEL_FALLBACK]
        last_error: Exception | None = None
        for m in models:
            try:
                work = [dict(x) for x in messages]
                parts: list[str] = []
                for _ in range(max_continuations + 1):
                    data = await self._attempt_all(
                        "chat",
                        lambda m=m, w=work: {"model": m, "messages": w,
                                             "max_tokens": max_tokens,
                                             "temperature": temperature},
                        config.AGNES_CHAT_URL, config.CHAT_TIMEOUT, user_id,
                    )
                    choice = data["choices"][0]
                    content = choice["message"]["content"]
                    if isinstance(content, list):
                        content = " ".join(
                            p.get("text", "") for p in content if isinstance(p, dict)
                        )
                    parts.append(content)
                    if choice.get("finish_reason") != "length":
                        break
                    work.append({"role": "assistant", "content": content})
                    work.append({"role": "user", "content":
                                 "Continue exactement là où tu t'es arrêté, sans répéter."})
                return "".join(parts)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
        raise RuntimeError(f"Chat impossible : {last_error}")

    async def image(self, prompt: str, size: str = "1024x1024",
                    model: str | None = None,
                    user_id: int | None = None) -> tuple[bytes, str]:
        models = [model] if model else config.AGNES_IMAGE_MODEL_FALLBACKS
        last_error: Exception | None = None
        for m in models:
            try:
                data = await self._attempt_all(
                    "image",
                    lambda m=m: {"model": m, "prompt": prompt, "size": size,
                                 "n": 1, "response_format": "b64_json"},
                    config.AGNES_IMAGE_URL, config.IMAGE_TIMEOUT, user_id,
                )
                b64 = data["data"][0].get("b64_json")
                if not b64:
                    raise RuntimeError("Réponse sans b64_json")
                return base64.b64decode(b64), m
            except Exception as exc:  # noqa: BLE001
                last_error = exc
        raise RuntimeError(f"Image impossible : {last_error}")

    async def chat_on_key(self, key_id: int, messages: list[dict],
                          model: str | None = None, max_tokens: int = 2000,
                          temperature: float = 0.7,
                          max_continuations: int = 2) -> str:
        """Chat épinglé sur UNE clé précise (le gouverneur RPM de l'appelant
        gère le rythme) — réutilise la quarantaine, les stats et la continuation."""
        await self.refresh_keys()
        state = self.states.get(key_id)
        if state is None:
            raise RuntimeError("Clé inconnue ou inactive")
        models = [model] if model else [config.AGNES_TEXT_MODEL,
                                        config.AGNES_TEXT_MODEL_FALLBACK]
        last_error: Exception | None = None
        for m in models:
            try:
                work = [dict(x) for x in messages]
                parts: list[str] = []
                for _ in range(max_continuations + 1):
                    data = await self._execute(
                        state, "chat",
                        {"model": m, "messages": work, "max_tokens": max_tokens,
                         "temperature": temperature},
                        config.AGNES_CHAT_URL, config.CHAT_TIMEOUT,
                    )
                    choice = data["choices"][0]
                    content = choice["message"]["content"]
                    if isinstance(content, list):
                        content = " ".join(
                            p.get("text", "") for p in content if isinstance(p, dict)
                        )
                    parts.append(content)
                    if choice.get("finish_reason") != "length":
                        break
                    work.append({"role": "assistant", "content": content})
                    work.append({"role": "user", "content":
                                 "Continue exactement là où tu t'es arrêté, sans répéter."})
                return "".join(parts)
            except Exception as exc:  # noqa: BLE001
                last_error = exc
        raise RuntimeError(f"Chat impossible (clé {key_id}) : {last_error}")

    async def image_on_key(self, key_id: int, prompt: str, size: str = "1024x1024",
                           user_id: int | None = None) -> tuple[bytes, str]:
        """Image épinglée sur UNE clé précise."""
        await self.refresh_keys()
        state = self.states.get(key_id)
        if state is None:
            raise RuntimeError("Clé inconnue ou inactive")
        last_error: Exception | None = None
        for m in config.AGNES_IMAGE_MODEL_FALLBACKS:
            try:
                data = await self._execute(
                    state, "image",
                    {"model": m, "prompt": prompt, "size": size, "n": 1,
                     "response_format": "b64_json"},
                    config.AGNES_IMAGE_URL, config.IMAGE_TIMEOUT,
                )
                b64 = data["data"][0].get("b64_json")
                if not b64:
                    raise RuntimeError("Réponse sans b64_json")
                return base64.b64decode(b64), m
            except Exception as exc:  # noqa: BLE001
                last_error = exc
        raise RuntimeError(f"Image impossible (clé {key_id}) : {last_error}")

    async def parallel_images(self, prompts: list[str], size: str,
                              on_one, user_id: int | None = None) -> None:
        """Lance les prompts en vagues parallèles (une clé = une image à la fois)."""
        await self.refresh_keys()
        sem = asyncio.Semaphore(max(1, len(self.states) or 1))

        async def one(p: str):
            async with sem:
                try:
                    data, model = await self.image(p, size, user_id=user_id)
                    await on_one(p, data, model, None)
                except Exception as exc:  # noqa: BLE001
                    await on_one(p, b"", "", str(exc))

        await asyncio.gather(*(one(p) for p in prompts))


dispatcher = Dispatcher()


def key_stats_snapshot(user_id: int | None = None) -> list[dict]:
    query = (
        "SELECT k.id, k.user_id, k.label, k.active, s.requests_total, s.requests_ok,"
        " s.requests_fail, s.tokens_total, s.images_total, s.fail_streak,"
        " s.quarantined_until"
        " FROM api_keys k LEFT JOIN key_stats s ON s.key_id = k.id"
    )
    params: tuple = ()
    if user_id is not None:
        query += " WHERE k.user_id = ? OR k.user_id IS NULL"
        params = (user_id,)
    rows = db().execute(query + " ORDER BY k.id", params).fetchall()
    out = []
    now = time.time()
    for r in rows:
        d = dict(r)
        q_until = d.pop("quarantined_until", 0) or 0
        d["quarantined"] = q_until > now
        st = dispatcher.states.get(r["id"])
        d["in_flight"] = st.in_flight if st else 0
        out.append(d)
    return out
