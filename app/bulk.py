"""Bulk d'images : file d'attente, vagues parallèles, reprise, média local."""
from __future__ import annotations

import asyncio
import base64
import time
import uuid

from . import config
from .db import db
from .dispatcher import dispatcher

JOBS: dict[int, asyncio.Task] = {}
MEDIA = config.MEDIA_DIR / "images"


def build_prompt(prompt: str, style_prompt: str | None) -> str:
    if not style_prompt:
        return prompt
    return (style_prompt.replace("{{scene}}", prompt)
            .replace("[scene]", prompt)
            if "{{scene}}" in style_prompt or "[scene]" in style_prompt
            else style_prompt + "\n\nSCENE: " + prompt)


async def run_job(job_id: int) -> None:
    conn = db()
    job = conn.execute("SELECT * FROM image_jobs WHERE id = ?", (job_id,)).fetchone()
    if not job:
        return
    conn.execute("UPDATE image_jobs SET status = 'running' WHERE id = ?", (job_id,))
    conn.commit()

    style = None
    if job["style_slug"]:
        row = conn.execute("SELECT prompt FROM image_styles WHERE slug = ? AND active = 1",
                           (job["style_slug"],)).fetchone()
        style = row["prompt"] if row else None

    # Reprise : on ne régénère pas ce qui est déjà fait
    done_count = conn.execute(
        "SELECT COUNT(*) FROM images WHERE job_id = ?", (job_id,)
    ).fetchone()[0]
    remaining = max(0, job["total"] - done_count)

    async def on_one(prompt: str, data: bytes, model: str, error: str | None) -> None:
        conn2 = db()
        if error:
            conn2.execute("UPDATE image_jobs SET failed = failed + 1 WHERE id = ?",
                          (job_id,))
        else:
            name = f"{int(time.time())}_{uuid.uuid4().hex[:8]}.png"
            path = MEDIA / name
            path.write_bytes(data)
            conn2.execute(
                "INSERT INTO images(job_id, user_id, prompt, style_slug, model, file_path)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (job_id, job["user_id"], prompt, job["style_slug"], model,
                 f"media/images/{name}"),
            )
            conn2.execute("UPDATE image_jobs SET done = done + 1 WHERE id = ?", (job_id,))
        conn2.commit()

    try:
        wave = max(1, config.get_int_setting(conn, "bulk_wave_size", 10))
        for i in range(0, remaining, wave):
            current = db().execute("SELECT status FROM image_jobs WHERE id = ?",
                                   (job_id,)).fetchone()
            if not current or current["status"] == "cancelled":
                break
            chunk = [build_prompt(job["prompt"], style)] * min(wave, remaining - i)
            await dispatcher.parallel_images(chunk, job["size"], on_one,
                                             user_id=job["user_id"])
        status = db().execute("SELECT status FROM image_jobs WHERE id = ?",
                              (job_id,)).fetchone()
        if status and status["status"] == "running":
            db().execute("UPDATE image_jobs SET status = 'done' WHERE id = ?", (job_id,))
            db().commit()
    except Exception as exc:  # noqa: BLE001
        db().execute("UPDATE image_jobs SET status = 'error' WHERE id = ?", (job_id,))
        db().commit()
        raise


def start_job(job_id: int) -> None:
    JOBS[job_id] = asyncio.ensure_future(run_job(job_id))


def save_image_bytes(data: bytes) -> str:
    name = f"{int(time.time())}_{uuid.uuid4().hex[:8]}.png"
    (MEDIA / name).write_bytes(data)
    return f"media/images/{name}"
