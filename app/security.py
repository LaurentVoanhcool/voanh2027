"""Sécurité : hachage PBKDF2, sessions cookie."""
from __future__ import annotations

import hashlib
import secrets

from .db import db

SESSION_COOKIE = "voanh_session"


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000)
    return f"{salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, digest = stored.split("$", 1)
    except ValueError:
        return False
    calc = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000)
    return secrets.compare_digest(calc.hex(), digest)


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    db().execute("INSERT INTO sessions(token, user_id) VALUES (?, ?)", (token, user_id))
    db().commit()
    return token


def destroy_session(token: str) -> None:
    db().execute("DELETE FROM sessions WHERE token = ?", (token,))
    db().commit()


def current_user(request) -> dict | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    row = db().execute(
        "SELECT u.id, u.username, u.email, u.role, u.onboarding_done, u.profile_json"
        " FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ?",
        (token,),
    ).fetchone()
    if not row:
        return None
    return dict(row)


def require_user(request) -> dict:
    user = current_user(request)
    if not user:
        from fastapi import HTTPException

        raise HTTPException(status_code=401, detail="Non connecté")
    return user


def require_admin(request) -> dict:
    user = require_user(request)
    if user["role"] != "admin":
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Admin requis")
    return user
