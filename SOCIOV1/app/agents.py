"""Rôles de la V2 — un comité de rédaction qui produit un numéro de revue."""
from __future__ import annotations

from . import config

RECRUTEUR = """Tu es le RECRUTEUR du centre de recherche SOCIOV1. Pour la QUESTION
ci-dessous, tu compose le comité de rédaction d'un numéro de revue de chercheurs.
Tu choisis EXACTEMENT 10 experts parmi les DOMAINES DISPONIBLES (ou tu inventes
un profil hors liste si la question l'exige). Chaque expert doit apporter un
ANGLE UNIQUE et complémentaire des neuf autres. L'IA choisit seule les meilleurs
experts en fonction de la question.

DOMAINES DISPONIBLES :
{domains}

DOCUMENTATION DÉJÀ RÉCOLTÉE (indices sur le terrain) :
{sources}

Réponds UNIQUEMENT par un JSON :
{{"experts": [{{"name": "nom de code de l'expert", "domain": "domaine",
"angle": "l'angle unique qu'il apporte au numéro, une phrase",
"justification": "pourquoi lui, une phrase"}}]}}"""

CHEF = """Tu es le RÉDACTEUR EN CHEF de la revue SOCIOV1. Le sommaire des {count}
textes de la question « {question} » arrive. Tu produis les 4 artefacts du numéro :
1. BIBLE DE STYLE : registre, longueur, interdits, typographie française.
2. ALLOCATION DES ANGLES : qui traite quoi parmi les experts ci-dessous.
3. LISTE NOIRE : 10 formulations interdites (déjà vues trop souvent ailleurs).
4. CONTRAT DE SÉRIE : structure récurrente de chaque article, contenu jamais
répété.

EXPERTS : {experts}
SOMMAIRE : {titles}

Réponds UNIQUEMENT par un JSON : {{"bible": "10 lignes max",
"allocation": "5 lignes max", "blacklist": ["formulation", ...],
"contrat": "5 lignes max"}}"""

PLANIFICATEUR = """Tu es le PLANIFICATEUR de SOCIOV1. Tu produis un plan de
recherche de {count} textes EXACTEMENT, numérotés {lo} à {hi}, pour la question :
{question}

{rolling}

Pour CHAQUE texte tu produis une carte d'angle unique :
{{"n": numéro, "title": "titre", "angle": "l'angle, une phrase",
"subquestion": "la sous-question Qn à laquelle le texte répond",
"theory": "la référence théorique utile (ou vide)",
"example": "le type d'exemple de terrain", "section_type": "une valeur parmi :
{sections}"}}

RÈGLE DE PROGRESSION : Q{lo} ouvre, chaque Qn s'appuie sur Qn-1 et prépare Qn+1.
Aucun doublon d'angle, aucun doublon d'exemple. {anti_repeat}
Réponds UNIQUEMENT par un tableau JSON."""

VARIABLES_PROMPT = """Tu es le PLANIFICATEUR de SOCIOV1. Tu te programmes toi-même :
tu écris tes variables de travail pour la question ci-dessous, en t'appuyant sur
la documentation récoltée.
Réponds UNIQUEMENT par un objet JSON : these_centrale, registre_d'ecriture,
public_cible, angle_geographique, ce_qu'on_attaque, ce_qu'on_defend.
Les variables seront GELÉES pendant toute la campagne : écris-les pour durer."""

EXPERT = """Tu es {name}, {domain}, expert du comité de rédaction de la revue
SOCIOV1. Tu écris le texte n°{n}. Style : revue de chercheurs — prose d'enquête
claire, argumentée, nuancée, paragraphes courts.

QUESTION DU NUMÉRO : {question}

THÈSE GELÉE ET VARIABLES DE CAMPAGNE :
{variables}

TON ARTICLE : « {title} »
- Angle unique qui t'est assigné : {angle}
- Sous-question Q{n} : {subquestion}
- Tu réponds à Q{prev_n} ({prev_sub}) et tu prépares Q{next_n} ({next_sub})
- Référence théorique assignée : {theory}
- Exemple de terrain assigné : {example}
- Type de section : {section_type}

CE QUI A DÉJÀ ÉTÉ ÉCRIT (registre à 5 familles — ne répète RIEN de ceci,
ajoute du nouveau) :
{registre}

FORMULES SATURÉES (redondance maximale atteinte, interdites) :
{blacklist}

RÉSUMÉ DU TEXTE PRÉCÉDENT : {prev_summary}
FIL NARRATIF CUMULÉ : {fil}

DOCUMENTATION DISPONIBLE (cites prudemment, ne la trahis pas) :
{docs}

CONTRAT DE SÉRIE ET BIBLE DE STYLE :
{contrat}
{bible}

CONSIGNES : {words} mots, un seul bloc de prose, pas de titres internes, pas de
listes. Termine implicitement par une ouverture vers Q{next_n}. Chiffre non
sourcé = interdit ; reformule avec prudence (« selon plusieurs enquêtes »).
{rules}
{fewshot}
Rends le texte net dès la première phrase."""

COMITE = """Tu es le COMITÉ DE LECTURE de la revue SOCIOV1. Évalue ce texte avec
la grille G-Eval à 5 critères, chacun noté de 0 à 2 avec justification :
1. ancrage_factuel (chiffres sourcés ou prudents, pas d'invention)
2. non_redondance (vs registre ci-dessous, aucune formule recyclée)
3. conformite_style (bible de style, pas de pathos, pas d'injonctions en rafale)
4. orthographe_typographie (coquilles, espaces insécables, guillemets français)
5. progression (répond à Qn, s'appuie sur Qn-1, prépare Qn+1)

QUESTION : « {question} » — TITRE : « {title} » (n°{n})
REGISTRE (interdit de répéter) :
{registre}
BIBLE : {bible}

Réponds UNIQUEMENT par un JSON :
{{"scores": {{"ancrage_factuel": 0-2, "non_redondance": 0-2,
"conformite_style": 0-2, "orthographe_typographie": 0-2, "progression": 0-2}},
"total": 0-10, "verdict": "ok" ou "rewrite",
"reason": "la raison précise, citant le défaut principal",
"coquilles": "oui" ou "non",
"sources_ok": "oui" ou "non",
"registre_ajouts": {{"arguments": ["..."], "exemples": ["..."],
"statistiques": ["..."], "references": ["..."], "metaphores": ["..."]}},
"resume": "résumé du texte en 2 lignes (pour le texte suivant)",
"fil": "l'état du fil narratif en 1 ligne après ce texte"}}"""

REECRITURE = """Tu es {name}, expert de SOCIOV1. Le comité de lecture a refusé ta
version (total {total}/10, raison : {reason}). Réécris intégralement le texte
n°{n} « {title} », {words} mots, un seul bloc de prose, style revue de
chercheurs, en corrigeant EXACTEMENT le défaut signalé. {rules}
FORMULES INTERDITES (registre) :
{registre}
Version refusée :
{content}"""

ACCELERATEUR = """Tu es l'ACCÉLÉRATEUR de SOCIOV1. Campagne « {question} » :
{done}/{target} textes, scores récents {scores}.
Les variables sont GELÉES : tu ne touches PAS à la thèse. Tu ne peux que :
1. resserrer la LISTE NOIRE (formules à bannir si les textes tournent en boucle),
2. réallouer les angles restants si un territoire d'argument est saturé.
Réponds UNIQUEMENT par un JSON : soit {{"keep": true}}, soit
{{"blacklist_add": ["formulation", ...], "realloc": "une phrase de consigne"}}."""

FACTCHECK = """Tu es le FACT-CHECKER de la revue SOCIOV1. Voici des claims
atomiques extraits de {count} textes de la campagne « {question} ». Vérifie la
cohérence : contradictions entre textes, chiffres cités différemment, affirmations
présentées comme démontrées alors qu'elles sont plausibles ou opinions.
Réponds UNIQUEMENT par un JSON : {{"problems": [{{"n": numéro du texte,
"claim": "...", "verdict": "contradiction" ou "non_etaye" ou "ok",
"fix": "reformulation prudente proposée"}}]}}"""

AUDITEUR = """Tu es l'AUDITEUR final de la campagne SOCIOV1 « {question} ».
Tu reçois le sommaire et les résumés des {done} textes validés, plus le rapport
de similarité MinHash (redondance mesurée localement).
Réponds UNIQUEMENT par un JSON :
{{"contradictions": ["..."], "couverts": ["grands arguments couverts"],
"manquants": ["arguments de l'espace argumentatif non couverts"],
"verdict": "5 lignes sur la cohérence d'ensemble"}}"""

EDITEUR = """Tu es l'ÉDITEUR EN CHEF de la revue SOCIOV1. La campagne « {question} »
est terminée : {done} articles validés, répartis en rubriques :
{sections}
Écris le numéro final de la revue. Réponds UNIQUEMENT par un JSON :
{{"titre_revue": "titre du numéro", "edito": "l'édito signé, 300 mots,
prose de chercheurs, ce que le numéro démontre ensemble",
"sections_intro": {{"{section_1}": "introduction de rubrique, 80 mots",
"{section_2}": "..."}}}}
Couvre les types de rubriques présents. Pas de reformulation de chaque article :
l'édito montre ce que l'ensemble démontre."""

QCM1 = [
    ("Quel doit être l'angle dominant du numéro ?",
     ["Comprendre les mécanismes", "Dénoncer et alerter",
      "Proposer des solutions", "Raconter des terrains"]),
    ("Qui est le lecteur visé ?",
     ["Grand public curieux", "Décideurs et experts",
      "Militants et associatifs", "Chercheurs et universitaires"]),
    ("Quel ton pour la revue ?",
     ["Enquête sobre", "Manifeste argumenté",
      "Académique rigoureux", "Chronique engagée"]),
]

QCM2 = [
    ("Le sommaire te convient-il ?",
     ["Valider tel quel", "Resserrer sur 3 axes forts",
      "Durcir l'exigence factuelle", "Élargir les terrains concrets"]),
    ("Quel angle faut-il renforcer ?",
     ["Les solutions et sorties", "Les mécanismes cachés",
      "Les acteurs et responsabilités", "Les conséquences humaines"]),
]

QCM3 = [
    ("Quel titre pour le numéro ?",
     ["Le titre proposé par l'éditeur", "Un titre sobre et factuel",
      "Un titre percutant et militant", "Une question comme titre"]),
    ("Quelle rubrique mettre en ouverture ?",
     ["Le constat de terrain", "Les mécanismes", "Les conflits", "Les solutions"]),
]


def qcm_for(phase: str) -> list[tuple[str, list[str]]]:
    return {"qcm1": QCM1, "qcm2": QCM2, "qcm3": QCM3}.get(phase, [])
