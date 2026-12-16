"""Leecher de sources libres, gratuites, limitées, sans inscription.

Adapté des mécanismes de gpt-researcher (https://github.com/assafelovic/gpt-researcher)
— contrat de sortie commun {title, href, body}, échecs silencieux par source —
mais sans aucune dépendance ni clé API :
- DuckDuckGo : endpoint HTML public (pas d'package `ddgs`, pas de clé)
- arXiv      : API Atom export.arxiv.org
- PubMed     : E-utilities NCBI (esearch + esummary)
- Wikipédia  : API opensearch FR
- Crossref   : api.crossref.org/works
"""
from __future__ import annotations

import asyncio
import json
import re
from html import unescape

import httpx

from . import config
from .db import db

RESULTS_RE = re.compile(
    r'<a[^>]+class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.S)
SNIPPET_RE = re.compile(
    r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>', re.S)
TAG_RE = re.compile(r"<[^>]+>")
ATOM_ENTRY_RE = re.compile(r"<entry>(.*?)</entry>", re.S)


def _clean(text: str) -> str:
    return unescape(TAG_RE.sub("", text or "")).strip()


def _keywords(question: str) -> str:
    stop = {"le", "la", "les", "de", "des", "du", "un", "une", "et", "ou", "en",
            "dans", "pour", "qui", "que", "quoi", "comment", "pourquoi", "sur",
            "au", "aux", "à", "a", "the", "of", "and"}
    words = [w for w in re.findall(r"[a-zà-ÿ0-9-]{3,}", question.lower())
             if w not in stop]
    return " ".join(words[:8])


def _domain_words(*texts: str) -> set[str]:
    stop = {"le", "la", "les", "de", "des", "du", "un", "une", "et", "ou", "en",
            "dans", "pour", "qui", "que", "quoi", "comment", "pourquoi", "sur",
            "au", "aux", "à", "a", "the", "of", "and", "est", "sont", "être",
            "avec", "par", "plus", "tout", "tous", "cette", "ce", "cet", "son",
            "sa", "ses", "leur", "leurs", "nous", "vous", "il", "elle", "ils"}
    out: set[str] = set()
    for t in texts:
        out |= {w for w in re.findall(r"[a-zà-ÿ0-9]{4,}", (t or "").lower())
                if w not in stop}
    return out


def _relevant(doc: dict, domain: set[str], min_hits: int = 1) -> bool:
    if not domain:
        return True
    doc_words = _domain_words(doc.get("title", ""), doc.get("body", ""))
    return len(doc_words & domain) >= min_hits


async def _get(http: httpx.AsyncClient, url: str, **kwargs) -> str | None:
    try:
        resp = await http.get(url, timeout=config.SOURCES_TIMEOUT,
                              headers={"User-Agent": config.SOURCES_USER_AGENT},
                              follow_redirects=True, **kwargs)
        if resp.status_code == 200:
            return resp.text
    except Exception:  # noqa: BLE001 — échec silencieux, la source suivante prend le relais
        pass
    return None


async def duckduckgo(http: httpx.AsyncClient, query: str, max_results: int) -> list[dict]:
    html = await _get(http, "https://html.duckduckgo.com/html/",
                      params={"q": query})
    if not html:
        return []
    out = []
    for match, snippet in zip(RESULTS_RE.finditer(html), SNIPPET_RE.finditer(html)):
        href, title = match.group(1), _clean(match.group(2))
        if href.startswith("//"):
            href = "https:" + href
        if "duckduckgo.com" in href or not title:
            continue
        out.append({"kind": "duckduckgo", "title": title[:200], "href": href[:400],
                    "body": _clean(snippet.group(1))[:600]})
        if len(out) >= max_results:
            break
    return out


async def arxiv(http: httpx.AsyncClient, query: str, max_results: int) -> list[dict]:
    xml = await _get(http, "https://export.arxiv.org/api/query",
                     params={"search_query": f"all:{query}",
                             "max_results": max_results,
                             "sortBy": "relevance"})
    if not xml:
        return []
    out = []
    for entry in ATOM_ENTRY_RE.finditer(xml):
        block = entry.group(1)
        title = _clean(re.search(r"<title>(.*?)</title>", block, re.S).group(1)) \
            if re.search(r"<title>(.*?)</title>", block, re.S) else ""
        summary = _clean(re.search(r"<summary>(.*?)</summary>", block, re.S).group(1)) \
            if re.search(r"<summary>(.*?)</summary>", block, re.S) else ""
        link = re.search(r'<link[^>]+href="([^"]+)"', block)
        if title and summary:
            out.append({"kind": "arxiv", "title": title[:200],
                        "href": (link.group(1) if link else "")[:400],
                        "body": summary[:600]})
    return out


async def pubmed(http: httpx.AsyncClient, query: str, max_results: int) -> list[dict]:
    search_xml = await _get(
        http, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
        params={"db": "pubmed", "term": query, "retmax": max_results, "retmode": "xml"})
    if not search_xml:
        return []
    ids = re.findall(r"<Id>(\d+)</Id>", search_xml)
    if not ids:
        return []
    summary_xml = await _get(
        http, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
        params={"db": "pubmed", "id": ",".join(ids), "retmode": "json"})
    if not summary_xml:
        return []
    out = []
    try:
        data = json.loads(summary_xml).get("result", {})
        for pid in ids:
            doc = data.get(pid, {})
            title = doc.get("title", "")
            if title:
                out.append({"kind": "pubmed", "title": title[:200],
                            "href": f"https://pubmed.ncbi.nlm.nih.gov/{pid}/",
                            "body": f"{doc.get('source', '')} ({doc.get('pubdate', '')})"[:600]})
    except Exception:  # noqa: BLE001
        pass
    return out


async def wikipedia(http: httpx.AsyncClient, query: str, max_results: int) -> list[dict]:
    data = await _get(
        http, "https://fr.wikipedia.org/w/api.php",
        params={"action": "query", "list": "search", "srsearch": query,
                "srlimit": max_results, "format": "json"})
    if not data:
        return []
    out = []
    try:
        for hit in json.loads(data).get("query", {}).get("search", []):
            out.append({"kind": "wikipedia", "title": hit.get("title", "")[:200],
                        "href": f"https://fr.wikipedia.org/wiki/{hit.get('title', '').replace(' ', '_')}",
                        "body": _clean(hit.get("snippet", ""))[:600]})
    except Exception:  # noqa: BLE001
        pass
    return out


async def crossref(http: httpx.AsyncClient, query: str, max_results: int) -> list[dict]:
    data = await _get(http, "https://api.crossref.org/works",
                      params={"query": query, "rows": max_results})
    if not data:
        return []
    out = []
    try:
        for item in json.loads(data).get("message", {}).get("items", []):
            title = (item.get("title") or [""])[0]
            if title:
                out.append({"kind": "crossref", "title": title[:200],
                            "href": item.get("URL", "")[:400],
                            "body": f"{(item.get('container-title') or [''])[0]}"[:600]})
    except Exception:  # noqa: BLE001
        pass
    return out


FETCHERS = {"duckduckgo": duckduckgo, "arxiv": arxiv, "pubmed": pubmed,
            "wikipedia": wikipedia, "crossref": crossref}


async def gather(campaign_id: int, question: str, sub_queries: list[str] | None = None,
                 kinds: list[str] | None = None) -> int:
    """Récupère les sources libres pour la campagne, les stocke en base.
    Retourne le nombre de documents récupérés."""
    from .db import log_event
    conn = db()
    kinds = kinds or config.SOURCES_KINDS
    queries = [question] + [q for q in (sub_queries or [])
                            if isinstance(q, str) and q.strip()]
    domain = _domain_words(question, *queries)
    kw = _keywords(question)
    async with httpx.AsyncClient() as http:
        tasks = []
        for kind in kinds:
            fetcher = FETCHERS.get(kind)
            if not fetcher:
                continue
            for q in queries:
                tasks.append(fetcher(http, q or kw, config.SOURCES_MAX_PER_KIND))
        results = await asyncio.gather(*tasks, return_exceptions=True)
    n = 0
    dropped = 0
    seen_urls: set[str] = set()
    for res in results:
        if isinstance(res, Exception) or not res:
            continue
        for doc in res:
            url = doc.get("href", "")
            if url and url in seen_urls:
                continue
            if not _relevant(doc, domain):
                dropped += 1
                continue
            if url:
                seen_urls.add(url)
            conn.execute(
                "INSERT INTO sources(campaign_id, kind, title, body, url, keywords)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (campaign_id, doc["kind"], doc["title"], doc["body"],
                 doc["href"], kw))
            n += 1
    conn.commit()
    log_event(campaign_id, "LEECHER",
              f"{n} documents pertinents récupérés ({dropped} hors sujet écartés ; "
              f"sources libres sans clé : {', '.join(kinds)})")
    return n


def retrieve(campaign_id: int, title: str, limit: int = 3) -> list[dict]:
    """Retrieve-before-write : les documents les plus proches du titre,
    par recouvrement de mots (0 appel API)."""
    words = set(re.findall(r"[a-zà-ÿ0-9]{4,}", title.lower()))
    rows = db().execute("SELECT kind, title, body, url FROM sources"
                        " WHERE campaign_id = ?", (campaign_id,)).fetchall()
    scored = []
    for r in rows:
        doc_words = set(re.findall(r"[a-zà-ÿ0-9]{4,}", (r["title"] + " " + r["body"]).lower()))
        overlap = len(words & doc_words)
        if overlap:
            scored.append((overlap, r))
    scored.sort(key=lambda t: -t[0])
    return [dict(r) for _, r in scored[:limit]]
