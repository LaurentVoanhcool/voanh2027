"""Bootstrap VOANH 2027 : initialise la base et crée le compte admin.

Appelé par voanh2027.bat :
    python -m app.bootstrap <admin_password>
"""
from __future__ import annotations

import sys

from .db import init_db, db
from .security import hash_password


def main() -> None:
    init_db()
    conn = db()
    count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if count > 0:
        print(f"[OK] Base initialisee ({count} utilisateur(s) existant(s)).")
        return
    username = "laurent" if count == 0 else "admin"
    if len(sys.argv) > 1:
        password = sys.argv[1]
    else:
        password = "voanh2027"
    conn.execute(
        "INSERT INTO users(username, password_hash, role) VALUES (?, ?, 'admin')",
        (username, hash_password(password)),
    )
    conn.commit()
    print(f"[OK] Compte admin cree : {username} / {password}")
    print("     Changez ce mot de passe apres la premiere connexion.")


if __name__ == "__main__":
    main()
