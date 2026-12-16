"""SOCIO — Centre de recherche multi-agents (climat, justice environnementale, urgence).

Pas un chat : l'utilisateur écrit un sujet précis, le centre lance une mission
complète qui produit en bulk 200 textes cohérents via le pool de clés Agnes,
en respectant le RPM individuel de chaque clé.

Workflow (issu des patterns VOANH du repo) :
  BUREAU      DIRECTEUR DE RECHERCHE + débat (3 experts) → programme de recherche
              META-PROGRAMMEUR → l'IA crée ses PROPRES variables (axes, angles,
              tons, publics, figures, mots-ancre) et se programme par le haut.
  PROGRAMME   PLANIFICATEUR : brief par axe → matrice combinatoire de 200
              missions de texte (axe × angle × persona × ton × public × figure).
  PRODUCTION  un ouvrier-sociologue par clé, pipeline par texte :
              RÉDACTEUR → VÉRIFICATEUR (score + détection style mécanique)
              → RÉPARATEUR si score bas. Images d'axes en parallèle.
  COHÉRENCE   VÉRIFICATEUR GLOBAL (lot de 20) + ÉDITEUR : réparation des
              textes hors-sujet / redondants → rapport final.

L'IA n'est pas figée : l'utilisateur peut injecter une DIRECTIVE à chaud,
elle reprogramme les ouvriers dès le texte suivant.
"""
from __future__ import annotations

import asyncio
import json
import random
import re
import time

from app import bulk
from app.db import db
from app.dispatcher import dispatcher
from .keys import governor, get_rpms

SCHEMA = """
CREATE TABLE IF NOT EXISTS socio_missions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    subject TEXT NOT NULL,
    total INTEGER DEFAULT 200,
    phase TEXT DEFAULT 'bureau',
    status TEXT DEFAULT 'pending',
    with_images INTEGER DEFAULT 1,
    program TEXT DEFAULT '',
    variables_json TEXT DEFAULT '{}',
    report TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS socio_texts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mission_id INTEGER NOT NULL,
    n INTEGER NOT NULL,
    axis TEXT DEFAULT '',
    angle TEXT DEFAULT '',
    persona TEXT DEFAULT '',
    ton TEXT DEFAULT '',
    title TEXT DEFAULT '',
    content TEXT DEFAULT '',
    score INTEGER DEFAULT 0,
    meca INTEGER DEFAULT 0,
    repaired INTEGER DEFAULT 0,
    status TEXT DEFAULT 'planned',
    key_id INTEGER,
    model TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS socio_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mission_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    agent TEXT DEFAULT '',
    message TEXT DEFAULT '',
    payload_json TEXT DEFAULT '{}',
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS socio_keys (
    key_id INTEGER PRIMARY KEY,
    rpm INTEGER DEFAULT 12
);
"""

JOBS: dict[int, asyncio.Task] = {}
AGENT_STATE: dict[int, dict[str, dict]] = {}

ROSTER = [
    "DIRECTEUR DE RECHERCHE",
    "SOCILOGUE DES CATASTROPHES",
    "JURISTE DE LA JUSTICE ENVIRONNEMENTALE",
    "ÉCONOMISTE DE LA TRANSITION",
    "META-PROGRAMMEUR",
    "PLANIFICATEUR",
    "OUVRIERS SOCIOLOGUES",
    "VÉRIFICATEUR",
    "RÉPARATEUR",
    "VÉRIFICATEUR GLOBAL",
    "ÉDITEUR",
]

PERSONAS = [
    ("Analyste bourdieusien", "cartographie les champs de pouvoir et les capitaux derrière chaque conflit climatique"),
    ("Écologue politique", "montre qui s'approprie la nature et qui en paie le prix"),
    ("Sociologue urbain", "descend dans la rue, décrit les quartiers, les vagues de chaleur, les mobilités"),
    ("Anthropologue du climat", "part des rituels, des corps, des récits ordinaires face au dérèglement"),
    ("Journaliste d'investigation", "remonte les documents, les chiffres, les responsabilités précises"),
    ("Philosophe de l'urgence", "interroge le temps, la responsabilité envers les générations à venir"),
    ("Économiste hétérodoxe", "démonte les comptabilités qui externalisent la destruction"),
    ("Géographe des inégalités", "superpose cartes de pollution et cartes de pauvreté"),
    ("Juriste de l'environnement", "traque les failles du droit, les procès gagnés, les crimes impunis"),
    ("Narrateur de terrain", "donne la parole à une personne précise, une scène, un geste, une phrase entendue"),
]

FALLBACK_VARIABLES = {
    "axes": [
        "Justice environnementale et inégalités face au climat",
        "Urgence climatique : ce que la société refuse de voir",
        "Migrations climatiques et territorialité",
        "Travail, emplois et transition juste",
        "Alimentation, eau et sécheresses",
        "Villes, chaleur urbaine et santé publique",
        "Énergie : conflits d'appropriation et sobriété",
        "Catastrophes naturelles et réparations",
        "Jeunes générations et procès climatiques",
        "Action collective : manifestations, désobéissance, communs",
    ],
    "angles": [
        "les perdants invisibles", "le scandale des chiffres", "une scène vécue au ras du sol",
        "la responsabilité des puissants", "ce que la science dit et ce qu'on en fait",
        "les gagnants du dérèglement", "la dette écologique", "le temps qui s'accélère",
        "les solutions qui existent déjà", "les mensonges du greenwashing",
        "les lois et leurs angles morts", "les corps et la santé", "l'argent qui dort",
        "la peur et le déni", "les solidarités qui marchent", "la colère légitime",
        "les territoires sacrifiés", "l'histoire longue du désastre", "l'urgence démocratique",
        "le point de bascule",
    ],
    "publics": ["le grand public pressé", "les décideurs locaux", "les jeunes engagés",
                "les travailleurs en transition", "les sceptiques de bonne foi"],
    "tons": ["incisif et documenté", "lucide mais incarné", "indigné et précis",
             "didactique et frappant", "narratif et saisissant"],
    "figures": [
        "commencer par une scène concrète datée et située",
        "ouvrir sur un chiffre choc, sourcé, mis en perspective",
        "partir d'une citation ou d'une phrase entendue",
        "commencer par une question dérangeante",
        "ouvrir par un contre-exemple qui renverse l'évidence",
        "commencer par un détail minuscule qui dit tout",
        "ouvrir sur une décision prise dans un bureau fermé",
        "commencer par une image de territoire transformé",
        "ouvrir sur un rendez-vous manqué (sommet, promesse, deadline)",
        "commencer par ce qu'on ne dit pas dans les médias",
    ],
    "mots_ancres": ["injustice", "réparation", "urgence", "commun", "responsabilité",
                    "résilience", "désobéissance", "transition", "tribunal", "cartographie"],
    "interdits": [
        "formules toutes faites ('dans un monde en constante évolution', 'il est important de noter')",
        "listes mécaniques sans chair", "conclusions creuses qui répètent l'introduction",
        "neutralité qui évite de nommer les responsables", "jargon sans exemple",
    ],
}

INTERDITS_PROMPT = (
    "INTERDITS ABSOLUS (défauts classiques de l'IA, à esquiver) : "
    "ne commence JAMAIS par une formule générique ; pas de 'Dans un monde en constante"
    " évolution', pas de 'Il est important de noter' ; pas de listes mécaniques sans"
    " chair ; pas de conclusion qui répète l'introduction ; nomme les responsables et"
    " les lieux ; chaque phrase doit apporter un fait, une image ou un argument."
)


def init_db() -> None:
    conn = db()
    conn.executescript(SCHEMA)
    conn.commit()


_initialized = False


def ensure_db() -> None:
    """Idempotent : les sous-apps montées n'ont pas de lifespan, on crée
    les tables au premier appel."""
    global _initialized
    if _initialized:
        return
    init_db()
    _initialized = True


async def emit(mission_id: int, kind: str, agent: str = "", message: str = "",
               payload: dict | None = None) -> None:
    db().execute(
        "INSERT INTO socio_events(mission_id, kind, agent, message, payload_json)"
        " VALUES (?, ?, ?, ?, ?)",
        (mission_id, kind, agent, message[:2000],
         json.dumps(payload or {}, ensure_ascii=False)),
    )
    db().commit()


def set_agent(mission_id: int, name: str, state: str, note: str = "") -> None:
    AGENT_STATE.setdefault(mission_id, {})[name] = {"state": state, "note": note[:160]}


async def chat_pinned(key_id: int, messages: list[dict], max_tokens: int = 900,
                      temperature: float = 0.85) -> str:
    return await dispatcher.chat_on_key(
        key_id, messages, max_tokens=max_tokens, temperature=temperature,
    )


def _json_block(raw: str) -> dict:
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("pas de JSON")
    return json.loads(raw[start:end + 1])


# ---------------------------------------------------------------- phases

async def phase_bureau(mission: dict, user_id: int, keys: list[int]) -> None:
    mid = mission["id"]
    db().execute("UPDATE socio_missions SET phase='bureau' WHERE id=?", (mid,))
    db().commit()
    await emit(mid, "phase", "BUREAU", "Le bureau directeur se réunit sur le sujet.")

    subject = mission["subject"]
    set_agent(mid, "DIRECTEUR DE RECHERCHE", "working", "ouvre la séance")
    program = await chat_pinned(keys[0], [
        {"role": "system", "content":
            "Tu es le DIRECTEUR DE RECHERCHE du centre SOCIO, spécialisé en changement"
            " climatique, justice environnementale et actions urgentes. Rédige le"
            " programme de recherche : enjeux centraux, tensions à explorer, "
            "territoires et acteurs à documenter, angle critique assumé. 300 mots max,"
            " style dense, aucune formule creuse."},
        {"role": "user", "content": f"SUJET DE LA MISSION : {subject}"},
    ], max_tokens=800)
    set_agent(mid, "DIRECTEUR DE RECHERCHE", "done", "programme rédigé")
    await emit(mid, "agent", "DIRECTEUR DE RECHERCHE", program[:900])

    voices = [
        ("SOCILOGUE DES CATASTROPHES",
         "Tu es sociologue des catastrophes. En 100 mots max, dis ce que la société"
         " refuse de voir dans ce sujet : vulnérabilités, dénis, inégalités de vulnérabilité."),
        ("JURISTE DE LA JUSTICE ENVIRONNEMENTALE",
         "Tu es juriste de la justice environnementale. En 100 mots max, pointe les"
         " responsabilités juridiques, les procès possibles, les impunités."),
        ("ÉCONOMISTE DE LA TRANSITION",
         "Tu es économiste de la transition. En 100 mots max, démonte les comptabilités"
         " et montre où est l'argent, qui paie et qui profite."),
    ]
    debate = ""
    for name, instruction in voices:
        set_agent(mid, name, "working", "prend la parole")
        out = await chat_pinned(keys[len(debate) % len(keys)], [
            {"role": "system", "content": instruction},
            {"role": "user", "content": f"Sujet : {subject}\nProgramme : {program}\n"
                                        f"Débat en cours :\n{debate}"},
        ], max_tokens=350)
        debate += f"\n\n{name} : {out}"
        set_agent(mid, name, "done", "intervention déposée")
        await emit(mid, "agent", name, out[:600])

    set_agent(mid, "DIRECTEUR DE RECHERCHE", "working", "intègre le débat")
    program = await chat_pinned(keys[0], [
        {"role": "system", "content":
            "Tu es le DIRECTEUR DE RECHERCHE. Fusionne ton programme et les interventions"
            " du débat en un programme final resserré (250 mots max), sans perdre une"
            " tension importante."},
        {"role": "user", "content": f"Sujet : {subject}\n\nProgramme initial :\n{program}"
                                    f"\n\nDébat :{debate}"},
    ], max_tokens=700)
    set_agent(mid, "DIRECTEUR DE RECHERCHE", "done", "programme final")
    await emit(mid, "agent", "DIRECTEUR DE RECHERCHE", program[:900])

    set_agent(mid, "META-PROGRAMMEUR", "working", "crée ses propres variables")
    variables = FALLBACK_VARIABLES
    try:
        raw = await chat_pinned(keys[1 % len(keys)], [
            {"role": "system", "content":
                "Tu es le META-PROGRAMMEUR : tu te programmes par le haut. Crée les"
                " variables de la campagne de textes. Réponds UNIQUEMENT en JSON :"
                ' {"axes": [10 axes thématiques précis], "angles": [20 angles d\'attaque'
                ' courts], "publics": [5 publics cibles], "tons": [5 registres de style],'
                ' "figures": [10 dispositifs d\'ouverture imposés, concrets],'
                ' "mots_ancres": [15 mots-clés à faire vivre], "interdits": [5 défauts'
                ' de style IA à bannir]}. Chaque variable doit être adaptée au sujet,'
                " jamais générique."},
            {"role": "user", "content": f"Sujet : {subject}\nProgramme : {program}"},
        ], max_tokens=1200, temperature=0.9)
        data = _json_block(raw)
        for field in variables:
            values = data.get(field)
            if isinstance(values, list) and len(values) >= 3:
                variables[field] = [str(v) for v in values if str(v).strip()]
    except Exception:  # noqa: BLE001
        pass
    db().execute("UPDATE socio_missions SET program=?, variables_json=? WHERE id=?",
                 (program, json.dumps(variables, ensure_ascii=False), mid))
    db().commit()
    set_agent(mid, "META-PROGRAMMEUR", "done",
              f"{len(variables['axes'])} axes, {len(variables['angles'])} angles créés")
    await emit(mid, "variable", "META-PROGRAMMEUR",
               f"{len(variables['axes'])} axes · {len(variables['angles'])} angles · "
               f"{len(variables['tons'])} tons · {len(variables['figures'])} figures",
               variables)


def build_assignments(mid: int, mission: dict, variables: dict) -> list[dict]:
    conn = db()
    rng = random.Random(mid * 31 + 7)
    axes = variables["axes"]
    angles = variables["angles"]
    tons = variables["tons"]
    publics = variables["publics"]
    figures = variables["figures"]
    briefs = {r["axis"]: r["brief"] for r in conn.execute(
        "SELECT axis, brief FROM socio_axis_briefs WHERE mission_id=?", (mid,)
    ).fetchall()} if _has_axis_briefs() else {}
    out = []
    for n in range(1, mission["total"] + 1):
        axis = axes[(n - 1) % len(axes)]
        out.append({
            "n": n,
            "axis": axis,
            "brief": briefs.get(axis, ""),
            "angle": angles[(n * 7 + rng.randrange(3)) % len(angles)],
            "persona": PERSONAS[(n - 1) % len(PERSONAS)],
            "ton": tons[(n * 3) % len(tons)],
            "public": publics[(n * 2) % len(publics)],
            "figure": figures[(n * 11 + rng.randrange(2)) % len(figures)],
        })
    return out


def _has_axis_briefs() -> bool:
    row = db().execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='socio_axis_briefs'"
    ).fetchone()
    return row is not None


async def phase_programme(mid: int, mission: dict, variables: dict,
                          user_id: int, keys: list[int]) -> list[dict]:
    db().execute("UPDATE socio_missions SET phase='programme' WHERE id=?", (mid,))
    db().commit()
    await emit(mid, "phase", "PROGRAMME", "Le PLANIFICATEUR briefe chaque axe.")

    conn = db()
    conn.executescript(
        "CREATE TABLE IF NOT EXISTS socio_axis_briefs ("
        " mission_id INTEGER NOT NULL, axis TEXT NOT NULL, brief TEXT DEFAULT '',"
        " PRIMARY KEY(mission_id, axis));"
    )
    conn.commit()

    subject = mission["subject"]
    program = mission["program"]
    set_agent(mid, "PLANIFICATEUR", "working", f"{len(variables['axes'])} axes à briefe")

    async def brief_one(i: int, axis: str) -> None:
        key = keys[i % len(keys)]
        try:
            text = await chat_pinned(key, [
                {"role": "system", "content":
                    "Tu es le PLANIFICATEUR du centre SOCIO. En 2 phrases denses, écris"
                    " le brief de rédaction de cet axe : ce que chaque texte de l'axe"
                    " doit établir, avec un exemple concret à mobiliser."},
                {"role": "user", "content": f"Sujet global : {subject}\nAxe : {axis}"},
            ], max_tokens=220)
        except Exception:  # noqa: BLE001
            text = ""
        db().execute(
            "INSERT OR REPLACE INTO socio_axis_briefs(mission_id, axis, brief)"
            " VALUES (?, ?, ?)", (mid, axis, text))
        db().commit()
        await emit(mid, "agent", "PLANIFICATEUR", f"Axe {i + 1} briefé : {axis}", {"brief": text})

    await asyncio.gather(*(brief_one(i, a) for i, a in enumerate(variables["axes"])))

    assignments = build_assignments(mid, mission, variables)
    for a in assignments:
        db().execute(
            "INSERT INTO socio_texts(mission_id, n, axis, angle, persona, ton, status)"
            " VALUES (?, ?, ?, ?, ?, ?, 'planned')",
            (mid, a["n"], a["axis"], a["angle"], a["persona"][0], a["ton"]))
    db().commit()
    set_agent(mid, "PLANIFICATEUR", "done", f"{len(assignments)} textes programmés")
    await emit(mid, "program", "PLANIFICATEUR",
               f"Matrice de {len(assignments)} textes unique prête",
               {"total": len(assignments)})
    return assignments


def parse_check(raw: str) -> tuple[int, int, str]:
    score, meca, verdict = 5, 0, ""
    for line in raw.splitlines():
        up = line.upper()
        if up.startswith("SCORE"):
            digits = "".join(ch for ch in line if ch.isdigit())
            score = min(10, int(digits[:2] or 5))
        elif up.startswith("MECA"):
            meca = 1 if "oui" in line.lower() else 0
        elif up.startswith("VERDICT"):
            verdict = line.split(":", 1)[-1].strip()
    return score, meca, verdict


async def produce_one(key_id: int, mid: int, mission: dict, a: dict,
                      recent_titles: str, directives: list[str]) -> dict:
    """Pipeline par texte : RÉDACTEUR → VÉRIFICATEUR → RÉPARATEUR."""
    subject = mission["subject"]
    program = mission["program"][:700]
    persona_name, persona_desc = a["persona"]
    directive_block = ""
    if directives:
        directive_block = ("\nDIRECTIVES DE REPROGRAMMATION (priorité absolue, émises "
                           "par le bureau pendant la production) :\n- "
                           + "\n- ".join(directives))

    system = (
        f"Tu es {persona_name} au sein du centre de recherche SOCIO : {persona_desc}. "
        f"Registre : {a['ton']}. Public visé : {a['public']}. "
        f"{INTERDITS_PROMPT}. {directive_block}"
    )
    user = (
        f"MISSION : écris UN texte fulgurant, puissant, de 180 à 260 mots, en français.\n"
        f"Sujet global : {subject}\nAxe : {a['axis']}\n"
        + (f"Brief de l'axe : {a['brief']}\n" if a["brief"] else "")
        + f"Angle imposé : {a['angle']}\n"
        f"Ouverture imposée : {a['figure']} — respecte-la dès la première phrase.\n"
        f"Programme du centre : {program}\n"
        f"Textes déjà écrits (ne répète ni leurs titres ni leurs attaques) :\n{recent_titles}\n"
        f"Termine par une phrase d'appel ou d'urgence qui frappe. Commence par la ligne "
        f"'TITRE: <titre percutant>' puis le texte."
    )
    raw = await chat_pinned(key_id, [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ], max_tokens=900)
    title, body = split_title(raw)

    check = await chat_pinned(key_id, [
        {"role": "system", "content":
            "Tu es le VÉRIFICATEUR. Juge ce texte : qualité littéraire et sociologique,"
            " cohérence avec l'axe, style NON mécanique. Réponds EXACTEMENT :\n"
            "SCORE: <0 à 10>\nMECA: <oui|non — style IA mécanique ?>\n"
            "VERDICT: <une phrase>"},
        {"role": "user", "content": f"Axe : {a['axis']}\n\n{body[:1800]}"},
    ], max_tokens=150, temperature=0.2)
    score, meca, verdict = parse_check(check)

    repaired = 0
    if score < 8 or meca:
        fixed = await chat_pinned(key_id, [
            {"role": "system", "content":
                f"Tu es le RÉPARATEUR. Le vérificateur dit : {verdict} (score {score}/10,"
                f" mécanique: {'oui' if meca else 'non'}). Réécris le texte en version"
                f" fulgurante : même axe, même angle, même ouverture imposée, mais plus"
                f" dense, plus incarné, zéro formule générique. Garde le format "
                f"'TITRE: ...' puis le texte."},
            {"role": "user", "content": body},
        ], max_tokens=900)
        title, body = split_title(fixed)
        repaired = 1

    return {"title": title, "content": body, "score": score, "meca": meca,
            "repaired": repaired, "verdict": verdict}


def split_title(raw: str) -> tuple[str, str]:
    raw = raw.strip()
    match = re.match(r"^TITRE\s*[:\-—]\s*(.+?)\n", raw, flags=re.IGNORECASE)
    if match:
        return match.group(1).strip(), raw[match.end():].strip()
    lines = raw.split("\n", 1)
    return (lines[0][:120].strip(), lines[1].strip() if len(lines) > 1 else raw)


def recent_titles(mid: int) -> str:
    rows = db().execute(
        "SELECT title, n FROM socio_texts WHERE mission_id=? AND status='done'"
        " ORDER BY n DESC LIMIT 40", (mid,)).fetchall()
    return "\n".join(f"{r['n']}. {r['title']}" for r in reversed(rows))


async def phase_production(mid: int, mission: dict, assignments: list[dict],
                           user_id: int, keys: list[int], rpms: dict[int, int]) -> None:
    db().execute("UPDATE socio_missions SET phase='production' WHERE id=?", (mid,))
    db().commit()
    await emit(mid, "phase", "PRODUCTION",
               f"{len(keys)} clés en parallèle — RPM individuel respecté par clé.")
    set_agent(mid, "OUVRIERS SOCIOLOGUES", "working", f"{len(keys)} ouvriers actifs")

    queue: asyncio.Queue = asyncio.Queue()
    planned = db().execute(
        "SELECT id, n FROM socio_texts WHERE mission_id=? AND status='planned' ORDER BY n",
        (mid,)).fetchall()
    for row in planned:
        await queue.put(row["id"])
    total_jobs = queue.qsize()

    def get_directives() -> list[str]:
        row = db().execute(
            "SELECT variables_json FROM socio_missions WHERE id=?", (mid,)).fetchone()
        try:
            return list(json.loads(row["variables_json"] or "{}").get("directives", []))[-3:]
        except (ValueError, TypeError):
            return []

    async def worker(key_id: int) -> None:
        rpm = rpms.get(key_id, 12)
        fails = 0
        while True:
            if db().execute("SELECT status FROM socio_missions WHERE id=?",
                            (mid,)).fetchone()["status"] != "running":
                return
            try:
                text_id = queue.get_nowait()
            except asyncio.QueueEmpty:
                return
            row = db().execute("SELECT * FROM socio_texts WHERE id=?",
                               (text_id,)).fetchone()
            if not row or row["status"] != "planned":
                continue
            a = next((x for x in assignments if x["n"] == row["n"]), None)
            if a is None:
                continue
            ok = False
            for attempt in range(3):
                await governor.slot(key_id, rpm)
                try:
                    result = await produce_one(key_id, mid, mission, a,
                                               recent_titles(mid), get_directives())
                    fails = 0
                    db().execute(
                        "UPDATE socio_texts SET title=?, content=?, score=?, meca=?,"
                        " repaired=?, status='done', key_id=? WHERE id=?",
                        (result["title"], result["content"], result["score"],
                         result["meca"], result["repaired"], key_id, text_id))
                    db().commit()
                    await emit(mid, "text", f"OUVRIER · clé {key_id}",
                               result["title"], {
                                   "n": row["n"], "title": result["title"],
                                   "content": result["content"],
                                   "score": result["score"],
                                   "repaired": bool(result["repaired"]),
                                   "axis": a["axis"], "angle": a["angle"],
                                   "persona": a["persona"][0], "ton": a["ton"],
                               })
                    ok = True
                    break
                except Exception as exc:  # noqa: BLE001
                    fails += 1
                    await governor.penalize(key_id)
                    await emit(mid, "warn", f"OUVRIER · clé {key_id}",
                               f"Texte #{row['n']} tentative {attempt + 1} : {str(exc)[:160]}")
                    if fails >= 6 or str(exc).startswith("Chat impossible"):
                        break
            if not ok:
                db().execute("UPDATE socio_texts SET status='failed' WHERE id=?",
                             (text_id,))
                db().commit()
                await emit(mid, "warn", "PRODUCTION",
                           f"Texte #{row['n']} abandonné après échecs répétés.")
            set_agent(mid, "OUVRIERS SOCIOLOGUES", "working",
                      f"{total_jobs - queue.qsize()}/{total_jobs} textes")

    workers = [asyncio.create_task(worker(k)) for k in keys]
    await asyncio.gather(*workers)
    set_agent(mid, "OUVRIERS SOCIOLOGUES", "done", "production terminée")


async def run_axis_images(mid: int, mission: dict, variables: dict,
                          user_id: int, keys: list[int], rpms: dict[int, int]) -> None:
    for i, axis in enumerate(variables["axes"][:10]):
        if db().execute("SELECT status FROM socio_missions WHERE id=?",
                        (mid,)).fetchone()["status"] != "running":
            return
        key_id = keys[i % len(keys)]
        try:
            await governor.slot(key_id, rpms.get(key_id, 12))
            prompt = await chat_pinned(key_id, [
                {"role": "system", "content":
                    "Converts this sociological research axis into ONE vivid English"
                    " image prompt (max 55 words), documentary-photo style, no text in"
                    " image. Return ONLY the prompt."},
                {"role": "user", "content": f"{mission['subject']} — axe : {axis}"},
            ], max_tokens=120)
            data, model = await dispatcher.image_on_key(key_id, prompt, "1024x1024",
                                                        user_id=user_id)
            path = save_image_bytes(data)
            db().execute(
                "INSERT INTO images(job_id, user_id, prompt, style_slug, model, file_path)"
                " VALUES (NULL, ?, ?, 'socio', ?, ?)", (user_id, prompt, model, path))
            db().commit()
            await emit(mid, "image", "ILLUSTRATEUR", axis, {"url": "/" + path})
        except Exception as exc:  # noqa: BLE001
            await emit(mid, "warn", "ILLUSTRATEUR", f"Image axe « {axis} » : {str(exc)[:140]}")


async def phase_coherence(mid: int, mission: dict, user_id: int,
                          keys: list[int], rpms: dict[int, int]) -> None:
    db().execute("UPDATE socio_missions SET phase='coherence' WHERE id=?", (mid,))
    db().commit()
    await emit(mid, "phase", "COHÉRENCE", "Le VÉRIFICATEUR GLOBAL passe le corpus au crible.")

    set_agent(mid, "VÉRIFICATEUR GLOBAL", "working", "lecture par lots")
    texts = db().execute(
        "SELECT n, title, content FROM socio_texts WHERE mission_id=? AND status='done'"
        " ORDER BY n", (mid,)).fetchall()
    batches = [texts[i:i + 20] for i in range(0, len(texts), 20)]
    to_repair: list[int] = []
    report_parts: list[str] = []
    for b_idx, batch in enumerate(batches):
        key_id = keys[b_idx % len(keys)]
        await governor.slot(key_id, rpms.get(key_id, 12))
        corpus = "\n\n".join(f"#{t['n']} [{t['title']}] {t['content'][:220]}" for t in batch)
        try:
            raw = await chat_pinned(key_id, [
                {"role": "system", "content":
                    "Tu es le VÉRIFICATEUR GLOBAL d'un corpus de textes sociologiques."
                    " Détecte : doublons d'angle, textes hors-sujet, incohérences factuelles,"
                    " style mécanique. Réponds EXACTEMENT en JSON :"
                    ' {"report": "<2 phrases>", "reparer": [<numéros n>]} — reparer limité'
                    " aux cas graves (max 5 par lot)."},
                {"role": "user", "content": corpus},
            ], max_tokens=400, temperature=0.2)
            data = _json_block(raw)
            report_parts.append(str(data.get("report", "")).strip())
            for n in data.get("reparer", []):
                try:
                    to_repair.append(int(n))
                except (TypeError, ValueError):
                    continue
        except Exception as exc:  # noqa: BLE001
            report_parts.append(f"(lot {b_idx + 1} : vérification partielle — {str(exc)[:100]})")
    set_agent(mid, "VÉRIFICATEUR GLOBAL", "done",
              f"{len(to_repair)} textes à réparer")
    await emit(mid, "agent", "VÉRIFICATEUR GLOBAL",
               "Rapport : " + " ".join(report_parts)[:700],
               {"reparer": to_repair[:40]})

    if to_repair:
        set_agent(mid, "ÉDITEUR", "working", f"répare {len(to_repair)} textes")
        done = 0
        for n in to_repair[:30]:
            if db().execute("SELECT status FROM socio_missions WHERE id=?",
                            (mid,)).fetchone()["status"] != "running":
                return
            row = db().execute(
                "SELECT id, title, content FROM socio_texts WHERE mission_id=? AND n=?",
                (mid, n)).fetchone()
            if not row:
                continue
            key_id = keys[done % len(keys)]
            await governor.slot(key_id, rpms.get(key_id, 12))
            try:
                fixed = await chat_pinned(key_id, [
                    {"role": "system", "content":
                        "Tu es l'ÉDITEUR du centre SOCIO. Répare ce texte signalé par le"
                        " vérificateur global : cohérence avec le corpus, densité, zéro"
                        " formule mécanique. Garde le format 'TITRE: ...' puis le texte."},
                    {"role": "user", "content": row["content"][:2200]},
                ], max_tokens=900)
                title, body = split_title(fixed)
                db().execute(
                    "UPDATE socio_texts SET title=?, content=?, repaired=1 WHERE id=?",
                    (title, body, row["id"]))
                db().commit()
                done += 1
                await emit(mid, "text", "ÉDITEUR", title,
                           {"n": n, "title": title, "content": body,
                            "score": None, "repaired": True, "edited": True})
            except Exception as exc:  # noqa: BLE001
                await emit(mid, "warn", "ÉDITEUR", f"#{n} : {str(exc)[:140]}")
        set_agent(mid, "ÉDITEUR", "done", f"{done} textes réparés")

    stats = db().execute(
        "SELECT COUNT(*) c, AVG(score) s FROM socio_texts"
        " WHERE mission_id=? AND status='done'", (mid,)).fetchone()
    report = " ".join(report_parts)
    db().execute(
        "UPDATE socio_missions SET report=? WHERE id=?",
        (report, mid))
    db().commit()
    set_agent(mid, "VÉRIFICATEUR GLOBAL", "done",
              f"corpus validé : {stats['c']} textes, score moyen {round(stats['s'] or 0, 1)}")
    await emit(mid, "done", "CENTRE SOCIO",
               f"Mission terminée : {stats['c']} textes cohérents, score moyen "
               f"{round(stats['s'] or 0, 1)}/10.")


# ---------------------------------------------------------------- runner

async def run_mission(mission_id: int) -> None:
    conn = db()
    mission = dict(conn.execute(
        "SELECT * FROM socio_missions WHERE id=?", (mission_id,)).fetchone())
    if not mission:
        return
    conn.execute("UPDATE socio_missions SET status='running' WHERE id=?", (mission_id,))
    conn.commit()
    set_agent(mission_id, "CENTRE SOCIO", "working", "mission engagée")
    try:
        await emit(mission_id, "phase", "LANCEMENT",
                   f"Centre de recherche engagé sur : {mission['subject']}")
        await dispatcher.refresh_keys()
        keys = [k for k, s in dispatcher.states.items() if not s.quarantined_until > time.time()]
        if not keys:
            raise RuntimeError(
                "Aucune clé Agnes active — ajoutez vos clés dans Dashboard → Mes clés API.")
        rpms = get_rpms()
        await phase_bureau(mission, mission["user_id"], keys)
        if _cancelled(mission_id):
            return
        row = dict(conn.execute("SELECT * FROM socio_missions WHERE id=?",
                                (mission_id,)).fetchone())
        try:
            variables = json.loads(row["variables_json"] or "{}")
        except (ValueError, TypeError):
            variables = {}
        if not isinstance(variables, dict) or not variables.get("axes"):
            variables = FALLBACK_VARIABLES
        assignments = await phase_programme(mission_id, row, variables,
                                            mission["user_id"], keys)
        if _cancelled(mission_id):
            return

        tasks = [phase_production(mission_id, row, assignments,
                                  mission["user_id"], keys, rpms)]
        if mission["with_images"]:
            tasks.append(run_axis_images(mission_id, row, variables,
                                         mission["user_id"], keys, rpms))
        await asyncio.gather(*tasks)
        if _cancelled(mission_id):
            return

        row = dict(conn.execute("SELECT * FROM socio_missions WHERE id=?",
                                (mission_id,)).fetchone())
        await phase_coherence(mission_id, row, mission["user_id"], keys, rpms)
        conn.execute("UPDATE socio_missions SET status='done', phase='termine'"
                     " WHERE id=?", (mission_id,))
        conn.commit()
        set_agent(mission_id, "CENTRE SOCIO", "done", "mission terminée")
    except asyncio.CancelledError:
        conn.execute("UPDATE socio_missions SET status='cancelled' WHERE id=?",
                     (mission_id,))
        conn.commit()
        await emit(mission_id, "warn", "CENTRE SOCIO", "Mission annulée.")
    except Exception as exc:  # noqa: BLE001
        conn.execute("UPDATE socio_missions SET status='error' WHERE id=?",
                     (mission_id,))
        conn.commit()
        set_agent(mission_id, "CENTRE SOCIO", "error", str(exc)[:160])
        await emit(mission_id, "warn", "CENTRE SOCIO", f"Erreur : {str(exc)[:300]}")


def _cancelled(mission_id: int) -> bool:
    return db().execute("SELECT status FROM socio_missions WHERE id=?",
                        (mission_id,)).fetchone()["status"] == "cancelled"


def start_mission(mission_id: int) -> None:
    JOBS[mission_id] = asyncio.ensure_future(run_mission(mission_id))


def cancel_mission(mission_id: int) -> None:
    db().execute("UPDATE socio_missions SET status='cancelled' WHERE id=?",
                 (mission_id,))
    db().commit()


def mission_stats(mid: int) -> dict:
    row = db().execute(
        "SELECT COUNT(*) c,"
        " SUM(CASE WHEN status='done' THEN 1 ELSE 0 END) done,"
        " SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END) failed,"
        " SUM(CASE WHEN repaired=1 THEN 1 ELSE 0 END) repaired,"
        " AVG(CASE WHEN status='done' THEN score END) avg_score"
        " FROM socio_texts WHERE mission_id=?", (mid,)).fetchone()
    mission = db().execute("SELECT total, status, phase FROM socio_missions WHERE id=?",
                           (mid,)).fetchone()
    return {
        "total": mission["total"] if mission else 0,
        "status": mission["status"] if mission else "?",
        "phase": mission["phase"] if mission else "?",
        "done": row["done"] or 0,
        "failed": row["failed"] or 0,
        "repaired": row["repaired"] or 0,
        "avg_score": round(row["avg_score"] or 0, 1),
    }


def add_directive(mid: int, directive: str) -> None:
    conn = db()
    row = conn.execute("SELECT variables_json FROM socio_missions WHERE id=?",
                       (mid,)).fetchone()
    try:
        variables = json.loads(row["variables_json"] or "{}") if row else {}
    except (ValueError, TypeError):
        variables = {}
    directives = list(variables.get("directives", []))
    directives.append(directive[:400])
    variables["directives"] = directives[-10:]
    conn.execute("UPDATE socio_missions SET variables_json=? WHERE id=?",
                 (json.dumps(variables, ensure_ascii=False), mid))
    conn.commit()


async def reprogram(mid: int, directive: str) -> None:
    add_directive(mid, directive)
    set_agent(mid, "BUREAU — REPROGRAMMATION", "working", directive[:120])
    await emit(mid, "agent", "BUREAU — REPROGRAMMATION",
               f"Directive injectée à chaud : {directive}")
    stats = mission_stats(mid)
    await emit(mid, "agent", "BUREAU — REPROGRAMMATION",
               f"Les ouvriers appliqueront la directive dès le prochain texte "
               f"({stats['done']}/{stats['total']} déjà produits).")
