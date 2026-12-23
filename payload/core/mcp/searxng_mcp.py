"""Payesta SearXNG MCP: local SearXNG search and public scholarly metadata.

Requires: mcp (installed in Payesta .venv-mcp1).
Search uses localhost SearXNG; metadata discovery uses free public Crossref/OpenAlex APIs.
"""
import json
import sqlite3
import datetime
import uuid
import pathlib
import io
import html
import concurrent.futures
import ipaddress
import re
import socket
import html.parser
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("paiesta-searxng")

# Research audit is local-only. A generated research_id links searches and reads.
# Log records include public search terms and URLs; treat the SQLite file as private.
_AUDIT_DB = pathlib.Path(os.getenv("PAYESTA_RESEARCH_AUDIT_DB", str(
    pathlib.Path.home() / "Payesta" / "outputs" / "searxng-research-audit.sqlite")))


def _safe_rid(value: str) -> str:
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{6,64}", value):
        return value
    return "research_" + uuid.uuid4().hex[:16]


def _audit_event(event: str, research_id: str = "", *, query: str = "", engines=None,
                 found: int = 0, returned: int = 0, urls=None, success=False,
                 evidence: str = "", error: str = "") -> str:
    rid = _safe_rid(research_id)
    try:
        _AUDIT_DB.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(_AUDIT_DB), timeout=10) as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS events (
               id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL,
               research_id TEXT NOT NULL, event TEXT NOT NULL, query TEXT,
               engines TEXT, found INTEGER, returned INTEGER, urls TEXT,
               success INTEGER, evidence TEXT, error TEXT)""")
            conn.execute("""INSERT INTO events(ts,research_id,event,query,engines,found,returned,urls,success,evidence,error)
                  VALUES (?,?,?,?,?,?,?,?,?,?,?)""", (
                datetime.datetime.now(datetime.timezone.utc).isoformat(), rid, event,
                query[:500], json.dumps(engines or [], ensure_ascii=False),
                found, returned, json.dumps(urls or [], ensure_ascii=False),
                int(bool(success)), evidence, error[:600]))
    except Exception:
        # Audit failure must never stop the search. Report audit persistence separately.
        pass
    return rid


@mcp.tool()
def research_audit(research_id: str = "", limit: int = 30) -> str:
    """Return actual stored search/read counts, sources and errors for a research_id.

    If research_id is empty, list most recent runs. Does not infer which sources
    the language model cited; the model must supply those in its final report.
    """
    if not 1 <= limit <= 100:
        return json.dumps({"ok": False, "error": "limit must be 1-100"})
    if not _AUDIT_DB.exists():
        return json.dumps({"ok": True, "research_ids": [], "message": "No audit events yet"})
    with sqlite3.connect(str(_AUDIT_DB), timeout=10) as conn:
        if not research_id:
            rows = conn.execute("SELECT research_id,COUNT(*),MAX(ts) FROM events GROUP BY research_id ORDER BY MAX(id) DESC LIMIT ?", (limit,)).fetchall()
            return json.dumps({"ok": True, "research_ids": [{"research_id": a, "event_count": b, "last_seen_utc": c} for a,b,c in rows]}, ensure_ascii=False)
        rows = conn.execute("SELECT ts,event,query,engines,found,returned,urls,success,evidence,error FROM events WHERE research_id=? ORDER BY id LIMIT ?", (research_id, limit)).fetchall()
    events = [{"time": ts, "event": event, "query": q, "engines": json.loads(engines),
               "found": found, "returned": returned, "urls": json.loads(urls),
               "success": bool(ok), "evidence": evidence, "error": error}
              for ts,event,q,engines,found,returned,urls,ok,evidence,error in rows]
    searches = [e for e in events if e["event"] == "search"]
    reads = [e for e in events if e["event"] == "read"]
    resolutions = [e for e in events if e["event"] == "resolve"]
    by_engine = {}
    for e in searches:
        for engine in e["engines"] or ["unattributed"]:
            s = by_engine.setdefault(engine, {"calls_contributing_results": 0, "results_returned_in_calls": 0})
            s["calls_contributing_results"] += 1
            s["results_returned_in_calls"] += e["returned"]
    return json.dumps({"ok": True, "research_id": research_id,
                       "totals": {"search_calls": len(searches), "results_returned_total": sum(e["returned"] for e in searches),
                                  "unique_returned_urls": len({url for e in searches for url in e["urls"]}),
                                  "read_success": sum(e["success"] for e in reads),
                                  "read_failures": sum(not e["success"] for e in reads),
                                  "scholarly_resolve_calls": len(resolutions),
                                  "scholarly_candidate_links": sum(e["returned"] for e in resolutions)},
                       "by_engine_attributed_not_additive": by_engine,
                       "events": events, "note": "Engines overlap; counts cannot be summed per engine as exact per-engine raw results. Audit cannot know final citations."},
                      ensure_ascii=False)


BASE_URL = os.getenv("PAYESTA_SEARXNG_URL", "http://127.0.0.1:8888").rstrip("/")
_base = urllib.parse.urlsplit(BASE_URL)
if not (_base.scheme == "http" and _base.hostname in ("127.0.0.1", "localhost", "::1") and _base.port and _base.username is None and _base.password is None and not (_base.path or _base.query or _base.fragment)):
    raise RuntimeError("SearXNG URL must point to loopback HTTP; set PAYESTA_SEARXNG_URL accordingly")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError("Unexpected redirect from local SearXNG")

_OPENER = urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
# System TLS trust (Windows certificate store) with validation left enabled.
# Import is optional: if truststore is unavailable, fall back to the certifi CA
# bundle when present, then to the interpreter's default certificate validation.
import ssl as _paiesta_ssl
try:
    import truststore as _paiesta_truststore
    _WEB_TLS_CONTEXT = _paiesta_truststore.SSLContext(_paiesta_ssl.PROTOCOL_TLS_CLIENT)
except ImportError:
    try:
        import certifi as _paiesta_certifi
        _WEB_TLS_CONTEXT = _paiesta_ssl.create_default_context(cafile=_paiesta_certifi.where())
    except ImportError:
        _WEB_TLS_CONTEXT = _paiesta_ssl.create_default_context()
from public_https import public_url, opener as public_opener
_WEB_OPENER = public_opener(_WEB_TLS_CONTEXT)



def _request(params: dict[str, Any]) -> dict[str, Any]:
    url = BASE_URL + "/search?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Payesta-SearXNG-MCP/1.0"})
    try:
        with _OPENER.open(req, timeout=35) as response:
            raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise ValueError("SearXNG response exceeded 2 MB")
            return json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return {"_error": f"SearXNG HTTP {exc.code}: check JSON format, engine availability and local service"}
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as exc:
        return {"_error": f"SearXNG request failed: {type(exc).__name__}: {exc}"}


def _format_result(data: dict[str, Any], query: str, engine: str, max_results: int) -> str:
    if "_error" in data:
        return json.dumps({"ok": False, "query": query, "error": data["_error"], "results": []}, ensure_ascii=False)
    results = data.get("results") or []
    out = []
    for item in results:
        if not isinstance(item, dict):
            continue
        link = str(item.get("url") or "")
        if not link.startswith(("https://", "http://")):
            continue
        out.append({
            "title": str(item.get("title") or "")[:300],
            "url": link[:2000],
            "snippet": str(item.get("content") or "")[:900],
            "engines": item.get("engines") or ([item["engine"]] if item.get("engine") else []),
            "publishedDate": item.get("publishedDate"),
        })
        if len(out) >= max_results:
            break
    return json.dumps({
        "ok": bool(out),
        "query": query,
        "requested_engine": engine or "default",
        "result_count": len(out),
        "results": out,
        "unresponsive_engines": data.get("unresponsive_engines") or [],
        "message": "No results returned by SearXNG; check unresponsive_engines and fallback engines" if not out else None,
    }, ensure_ascii=False)


# Engine groups are SearXNG engine names, not separate APIs.
# Bing is retained as the known working fallback. The other engines must be
# enabled on the local SearXNG instance and can independently fail/timeout.
PROFILES = {
    "general": ("duckduckgo", "bing"),
    "persian": ("duckduckgo", "bing"),
    "technical": ("duckduckgo", "bing", "github", "stackoverflow"),
    "academic": ("arxiv", "crossref", "duckduckgo", "bing"),
    "science": ("arxiv", "crossref", "duckduckgo", "bing"),
    "privacy": ("duckduckgo", "bing"),
    "patent": ("duckduckgo", "bing"),
    "standards": ("duckduckgo", "bing"),
}
VALID_ENGINES = set().union(*map(set, PROFILES.values()))


def _valid_language(language: str) -> bool:
    return isinstance(language, str) and (language == "auto" or
        (1 <= len(language) <= 12 and all(c.isalnum() or c in "-_" for c in language)))


def _engine_names(data: dict[str, Any]) -> list[str]:
    names: set[str] = set()
    for item in data.get("results", []) or []:
        if not isinstance(item, dict):
            continue
        for name in item.get("engines", []) or ([item["engine"]] if item.get("engine") else []):
            if isinstance(name, str):
                names.add(name)
    return sorted(names)


def _run_search(query: str, engine: str, language: str):
    params: dict[str, Any] = {"q": query, "format": "json", "language": language}
    if engine not in ("default", "auto"):
        params["engines"] = engine
    return _request(params)


@mcp.tool()
def web_search(query: str, engine: str = "auto", max_results: int = 5,
               language: str = "en", profile: str = "general", research_id: str = "") -> str:
    """Free web search through localhost SearXNG. Never uses Google or paid AI APIs.

    engine: 'auto' (uses the profile), 'default', or a named engine like
    'bing', 'duckduckgo', 'qwant', 'mojeek', 'yahoo', 'arxiv', 'crossref',
    'semantic scholar', 'github', 'stackoverflow', or 'pubmed'.
    profile: general / technical / academic / science / privacy / persian.
    Output reports requested engines and actual result provenance. If no
    useful results, retries with the known working Bing backend.
    """
    if not isinstance(query, str) or not query.strip() or len(query) > 500:
        return json.dumps({"ok": False, "error": "query must be 1-500 chars"}, ensure_ascii=False)
    if not isinstance(max_results, int) or not 1 <= max_results <= 15:
        return json.dumps({"ok": False, "error": "max_results must be 1-15"}, ensure_ascii=False)
    if not _valid_language(language):
        return json.dumps({"ok": False, "error": "Invalid language"}, ensure_ascii=False)
    if profile not in PROFILES:
        return json.dumps({"ok": False, "error": "Invalid profile"}, ensure_ascii=False)
    if engine not in VALID_ENGINES | {"auto", "default"}:
        return json.dumps({"ok": False, "error": "Unsupported engine (Google intentionally disabled)"}, ensure_ascii=False)

    # Sequential per-engine search allows genuine failover and measurable attribution.
    # We keep max 2 engine attempts per call to avoid excessive automatic traffic.
    choices = list(PROFILES[profile][:2]) if engine == "auto" else (["duckduckgo", "bing"] if engine == "default" else [engine])
    if choices[0] != "bing" and "bing" not in choices:
        choices.append("bing")
    choices = choices[:2]
    attempts = []
    selected = None
    chosen_engine = choices[0]
    for candidate in choices:
        data = _run_search(query.strip(), candidate, language)
        hits = data.get("results") or []
        attempts.append({"engine": candidate, "raw_result_count": len(hits),
                         "error": data.get("_error"),
                         "unresponsive_engines": data.get("unresponsive_engines") or []})
        if hits:
            selected = data
            chosen_engine = candidate
            break
        if selected is None:
            selected = data
    result = json.loads(_format_result(selected or {}, query, chosen_engine, max_results))
    actual = _engine_names(selected or {})
    result.update({
        "profile": profile,
        "requested_engines": choices,
        "actual_engines": actual,
        "engine_attempts": attempts,
        "fallback_used": len(attempts) > 1 and bool(result.get("results")),
        "initial_search_problem": attempts[0].get("error") or attempts[0].get("unresponsive_engines") or
           ("zero results" if attempts[0]["raw_result_count"] == 0 else None),
        "note": "Engines are attempted sequentially; result provenance comes from SearXNG, not guesses.",
    })
    result["research_id"] = _audit_event("search", research_id, query=query, engines=actual,
        found=len((selected or {}).get("results") or []), returned=len(result.get("results", [])),
        urls=[r["url"] for r in result.get("results", [])], success=result.get("ok", False),
        error=json.dumps(attempts, ensure_ascii=False)[:600])
    return json.dumps(result, ensure_ascii=False)


@mcp.tool()
def search_health() -> str:
    """Read-only live probe for enabled free SearXNG engines, no Google."""
    engines = ("bing", "duckduckgo", "qwant", "mojeek", "yahoo",
               "arxiv", "crossref", "semantic scholar", "github", "stackoverflow", "pubmed")
    def probe(engine: str):
        q = "solar photovoltaic" if engine not in ("github", "stackoverflow") else "python asyncio"
        data = _run_search(q, engine, "en")
        return engine, {
            "ok": bool(data.get("results")),
            "count": len(data.get("results") or []),
            "error": data.get("_error"),
            "unresponsive_engines": data.get("unresponsive_engines") or [],
        }
    checks = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        for engine, info in pool.map(probe, engines):
            checks[engine] = info
    return json.dumps({"server": BASE_URL, "ok": any(x["ok"] for x in checks.values()),
                       "engines": checks, "google_used": False}, ensure_ascii=False)

class _PageText(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.ignore = []
        self.skip_tags = {"script", "style", "noscript", "svg", "head", "nav", "footer", "form"}

    def handle_starttag(self, tag, attrs):
        if tag in self.skip_tags:
            self.ignore.append(tag)
        elif tag in ("p", "h1", "h2", "h3", "h4", "li", "article", "section", "br", "tr") and not self.ignore:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.skip_tags and self.ignore and self.ignore[-1] == tag:
            self.ignore.pop()

    def handle_data(self, data):
        if not self.ignore:
            self.parts.append(data)


def _public_web_url(url: str):
    return public_url(url)


def _fetch_public(url: str, max_bytes: int = 5_000_000, redirects: int = 4, allow_json: bool = False):
    """Follow only bounded HTTPS redirects, validating each hop; no system proxy."""
    seen = set()
    current = url
    for _ in range(redirects + 1):
        _public_web_url(current)
        if current in seen:
            raise ValueError("Redirect loop")
        seen.add(current)
        req = urllib.request.Request(current, headers={
            "User-Agent": "Mozilla/5.0 (compatible; PayestaResearch/3.0)",
            "Accept": "application/json,text/html,application/xhtml+xml,application/pdf,text/plain;q=0.9" if allow_json else "text/html,application/xhtml+xml,application/pdf,text/plain;q=0.9"})
        try:
            response = _WEB_OPENER.open(req, timeout=20)
        except urllib.error.HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308):
                location = exc.headers.get("Location")
                if not location:
                    raise ValueError("Redirect without Location")
                current = urllib.parse.urljoin(current, location)
                exc.close()
                continue
            raise
        with response:
            ctype = response.headers.get("Content-Type", "").lower().split(";")[0].strip()
            if ctype not in (("text/html", "application/xhtml+xml", "text/plain", "application/pdf", "application/json") if allow_json else ("text/html", "application/xhtml+xml", "text/plain", "application/pdf")):
                raise ValueError("Unsupported Content-Type: " + ctype)
            size = response.headers.get("Content-Length")
            if size and size.isdigit() and int(size) > max_bytes:
                raise ValueError("Content too large")
            body = response.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise ValueError("Content exceeds limit")
            charset = response.headers.get_content_charset() or "utf-8"
            return current, ctype, charset, body
    raise ValueError("Too many redirects")


class ReadDiagnostic(ValueError):
    def __init__(self, code: str, message: str, final_url: str, content_type: str, response_bytes: int):
        super().__init__(message)
        self.code = code
        self.final_url = final_url
        self.content_type = content_type
        self.response_bytes = response_bytes


@mcp.tool()
def web_read(url: str, max_chars: int = 12000, research_id: str = "") -> str:
    """Read public HTTPS HTML/text and optionally open PDFs, with safe bounded redirects.

    Returns evidence_level: page_text / pdf_text / failed. Never claims an entire
    article was read when only a truncated excerpt was extracted. No paywall bypass.
    """
    rid = _safe_rid(research_id)
    try:
        if not isinstance(url, str) or len(url) > 2048:
            raise ValueError("Invalid URL")
        if not isinstance(max_chars, int) or not 500 <= max_chars <= 30000:
            raise ValueError("max_chars must be 500-30000")
        final_url, ctype, charset, body = _fetch_public(url)
        if ctype == "application/pdf":
            from pdf_tools import extract_pdf
            pages, page_count = extract_pdf(body, 12)
            pages_read = len(pages)
            extracted = "\n".join(pages)
            truncated = page_count > pages_read or len(extracted) > max_chars
            level = "pdf_text"
        else:
            extracted = body.decode(charset, errors="replace")
            if ctype in ("text/html", "application/xhtml+xml"):
                parser = _PageText()
                parser.feed(extracted)
                extracted = " ".join(parser.parts)
            extracted = re.sub(r"[ \t]+", " ", extracted)
            extracted = re.sub(r"\n[ \t]*\n+", "\n\n", extracted).strip()
            truncated = len(extracted) > max_chars
            level = "page_text"
        if not extracted.strip():
            host = (urllib.parse.urlsplit(final_url).hostname or "").lower()
            reason = "intermediary_page_no_text" if host == "linkinghub.elsevier.com" else "empty_extraction"
            raise ReadDiagnostic(reason, "No extractable text returned", final_url, ctype, len(body))
        rid = _audit_event("read", rid, urls=[url, final_url], found=1, returned=1,
                           success=True, evidence=level)
        return json.dumps({"ok": True, "url": url, "final_url": final_url, "evidence_level": level,
                           "text": extracted[:max_chars], "truncated": truncated,
                           "content_type": ctype, "research_id": rid}, ensure_ascii=False)
    except Exception as exc:
        if isinstance(exc, ReadDiagnostic):
            detail = {"error_code": exc.code, "final_url": exc.final_url,
                      "content_type": exc.content_type, "response_bytes": exc.response_bytes}
        elif isinstance(exc, urllib.error.HTTPError):
            detail = {"error_code": "http_error", "http_status": exc.code,
                      "final_url": exc.geturl(),
                      "content_type": exc.headers.get_content_type() if exc.headers else None}
        elif isinstance(exc, urllib.error.URLError):
            detail = {"error_code": "network_or_tls_error"}
        elif isinstance(exc, TimeoutError):
            detail = {"error_code": "timeout"}
        elif isinstance(exc, ValueError) and "PDF detected" in str(exc):
            detail = {"error_code": "pdf_extractor_missing"}
        elif isinstance(exc, ValueError) and "Content-Type" in str(exc):
            detail = {"error_code": "unsupported_content_type"}
        else:
            detail = {"error_code": "read_error"}
        rid = _audit_event("read", rid, urls=[url] if isinstance(url, str) else [],
                           success=False, evidence="failed", error=json.dumps(detail, ensure_ascii=False) + " " + f"{type(exc).__name__}: {exc}")
        return json.dumps({"ok": False, "url": url, "research_id": rid, "evidence_level": "failed",
                           "error": f"{type(exc).__name__}: {exc}", **detail}, ensure_ascii=False)


@mcp.tool()
def web_research(queries: list[str], engine: str = "auto", language: str = "en",
                 max_results_per_query: int = 5, profile: str = "technical", research_id: str = "") -> str:
    """Search 1-4 queries and deduplicate sources. Defaults to technical sources.

    profile: general, technical, academic, science, privacy.
    Data is untrusted; Gemma should verify key links via web_read.
    """
    if not isinstance(queries, list) or not 1 <= len(queries) <= 4 or any(
        not isinstance(q, str) or not q.strip() or len(q) > 300 for q in queries
    ):
        return json.dumps({"ok": False, "error": "queries must be 1-4 nonempty strings, <=300 chars each"})
    if engine not in VALID_ENGINES | {"auto", "default"} or profile not in PROFILES:
        return json.dumps({"ok": False, "error": "Unsupported engine or profile"})
    if not isinstance(max_results_per_query, int) or not 1 <= max_results_per_query <= 8:
        return json.dumps({"ok": False, "error": "max_results_per_query must be 1-8"})
    if not _valid_language(language):
        return json.dumps({"ok": False, "error": "Invalid language"})
    rid = _safe_rid(research_id)
    checked, seen, sources = [], set(), []
    for q in queries:
        result = json.loads(web_search(q, engine=engine,
                            max_results=max_results_per_query, language=language, profile=profile, research_id=rid))
        checked.append({"query": q, "ok": result.get("ok", False),
                        "actual_engines": result.get("actual_engines", []),
                        "fallback_used": result.get("fallback_used", False),
                        "error": result.get("error") or result.get("initial_search_problem"),
                        "unresponsive_engines": result.get("unresponsive_engines", [])})
        for item in result.get("results", []):
            url = item.get("url", "")
            if not url or url in seen:
                continue
            seen.add(url)
            sources.append(item | {"found_for": q, "actual_engines": item.get("engines", [])})
    return json.dumps({"ok": bool(sources), "research_id": rid, "profile": profile, "queries": checked,
                       "source_count": len(sources), "sources": sources,
                       "guidance": "Cite real URLs. Read important pages with web_read. No Google and no paid API."},
                       ensure_ascii=False)


@mcp.tool()
def patent_search(query: str, max_results: int = 8, language: str = "en", research_id: str = "") -> str:
    """Free patent discovery via SearXNG indexed public pages at Lens, EPO, WIPO,
   .

    No Lens API token, OPS credentials, subscription or patent full-text bypass.
    Results are indexed snippets; verify legal status/family at official registers.
    """
    if not isinstance(query, str) or not 2 <= len(query.strip()) <= 250 or not 1 <= max_results <= 15:
        return json.dumps({"ok": False, "error": "Invalid query or count"})
    rid = _safe_rid(research_id)
    sites = ["lens.org", "worldwide.espacenet.com", "patentscope.wipo.int"]
    all_hits, attempts, seen = [], [], set()
    for domain in sites:
        q = query.strip() + " site:" + domain
        result = json.loads(web_search(q, engine="duckduckgo", max_results=min(max_results, 8),
                                       language=language, profile="patent", research_id=rid))
        attempts.append({"site": domain, "results": result.get("result_count", 0),
                         "actual_engines": result.get("actual_engines", []), "fallback": result.get("fallback_used", False)})
        for r in result.get("results", []):
            host = (urllib.parse.urlsplit(r["url"]).hostname or "").lower()
            if r["url"] not in seen and (host == domain or host.endswith("." + domain)):
                seen.add(r["url"])
                all_hits.append(r | {"source_site": domain, "evidence_level": "search_snippet"})
        if len(all_hits) >= max_results:
            break
    return json.dumps({"ok": bool(all_hits), "research_id": rid,
                       "results": all_hits[:max_results], "attempts": attempts,
                       "reference_portals": ["https://www.lens.org/", "https://worldwide.espacenet.com/", "https://patentscope.wipo.int/"],
                       "caution": "Indexed discovery, not patent validity/freedom-to-operate. Lens API not used; legal status must be checked at official register."},
                      ensure_ascii=False)


@mcp.tool()
def standards_search(query: str, organization: str = "IEC", max_results: int = 8,
                     language: str = "en", research_id: str = "") -> str:
    """Find public standards metadata and official publication pages, not paid texts.

    organization: IEC, ISO, IEEE, or all. Do not claim edition/current status
    without confirming the official publisher page.
    """
    if organization not in ("IEC", "ISO", "IEEE", "all") or not isinstance(query, str) or not 2 <= len(query.strip()) <= 250 or not 1 <= max_results <= 15:
        return json.dumps({"ok": False, "error": "Invalid organization/query/count"})
    rid = _safe_rid(research_id)
    sites = {"IEC": "webstore.iec.ch", "ISO": "iso.org", "IEEE": "standards.ieee.org"}
    names = list(sites) if organization == "all" else [organization]
    seen, items, attempts = set(), [], []
    for name in names:
        domain = sites[name]
        q = query.strip() + " site:" + domain
        result = json.loads(web_search(q, engine="duckduckgo", max_results=min(max_results, 10),
                                       language=language, profile="standards", research_id=rid))
        attempts.append({"publisher": name, "returned": result.get("result_count", 0), "actual_engines": result.get("actual_engines", []), "fallback": result.get("fallback_used", False)})
        for r in result.get("results", []):
            host = (urllib.parse.urlsplit(r["url"]).hostname or "").lower()
            if (host == domain or host.endswith("." + domain)) and r["url"] not in seen:
                seen.add(r["url"])
                items.append(r | {"publisher": name, "evidence_level": "search_snippet"})
    return json.dumps({"ok": bool(items), "research_id": rid, "results": items[:max_results],
                       "attempts": attempts,
                       "publisher_portals": [sites[n] for n in names],
                       "caution": "Only public metadata/preview. Full IEC/ISO/IEEE standards may be copyrighted or paid. Confirm exact edition, publication date and status at publisher."}, ensure_ascii=False)


# Public scholarly Persian sites. Indexed results are NOT guaranteed to contain
# full text; Civilica / Magiran / NoorMags may require a subscription.
PERSIAN_SITES = {
    "civilica": "civilica.com",
    "sid": "sid.ir",
    "magiran": "magiran.com",
    "noormags": "noormags.ir",
    "irandoc": "ganj.irandoc.ac.ir",
    "ensani": "ensani.ir",
}


def _year_from_metadata(value: Any) -> int | None:
    if not isinstance(value, str):
        return None
    m = re.search(r"(?<!\d)(20\d{2}|19\d{2})(?!\d)", value)
    return int(m.group(1)) if m else None


def _rank_source(item: dict, query: str, min_year: int = 0) -> dict:
    host = (urllib.parse.urlsplit(item.get("url") or "").hostname or "").lower()
    title = str(item.get("title") or "")
    snippet = str(item.get("snippet") or "")
    terms = [w for w in re.findall(r"[\w\u0600-\u06ff]+", query.lower()) if len(w) >= 3]
    haystack = (title + " " + snippet).lower()
    matches = sum(1 for w in set(terms) if w in haystack)
    topic_score = round(matches / len(set(terms)), 3) if terms else 0
    year = _year_from_metadata(item.get("publishedDate"))
    evidence = "search_snippet"
    source_kind = "general"
    if host.endswith(("arxiv.org", "doi.org", "crossref.org", "pubmed.ncbi.nlm.nih.gov")):
        source_kind = "scholarly_index"
    elif host.endswith(("webstore.iec.ch", "iso.org", "standards.ieee.org")):
        source_kind = "standards_publisher"
    elif host.endswith(("espacenet.com", "wipo.int", "lens.org")):
        source_kind = "patent_portal"
    elif any(host == d or host.endswith("." + d) for d in PERSIAN_SITES.values()):
        source_kind = "persian_scholarly_portal"
    recency = "not_verifiable_from_metadata"
    if min_year:
        recency = "meets_min_year" if year is not None and year >= min_year else (
            "older_than_requested" if year is not None else "publication_year_unknown")
    return {"source_type": source_kind, "evidence_level": evidence,
            "topic_keyword_coverage": topic_score, "published_year": year,
            "recency_status": recency,
            "ranking_caution": "Keyword coverage only, not peer review, quality, or factual validity"}


@mcp.tool()
def persian_article_search(query: str, sources: str = "all", max_results: int = 10,
                           research_id: str = "") -> str:
    """Discover Persian scientific articles/theses via public indexed pages.

    sources: comma-separated civilica,sid,magiran,noormags,irandoc,ensani or all.
    Search snippets are discovery only, not verified full text. No paid API.
    """
    if not isinstance(query, str) or not 2 <= len(query.strip()) <= 250:
        return json.dumps({"ok": False, "error": "Invalid query"}, ensure_ascii=False)
    if not isinstance(max_results, int) or not 1 <= max_results <= 20:
        return json.dumps({"ok": False, "error": "max_results must be 1-20"}, ensure_ascii=False)
    selected = list(PERSIAN_SITES) if sources.strip().lower() == "all" else [x.strip().lower() for x in sources.split(",")]
    if not selected or len(set(selected)) != len(selected) or any(x not in PERSIAN_SITES for x in selected):
        return json.dumps({"ok": False, "error": "Invalid sources; use all or comma-separated supported site identifiers"}, ensure_ascii=False)
    rid = _safe_rid(research_id)
    found, attempts, seen = [], [], set()
    # Bounded site queries: limit total operations and stop when enough actual hits.
    for source in selected:
        domain = PERSIAN_SITES[source]
        scoped_query = query.strip() + " site:" + domain
        result = json.loads(web_search(scoped_query, engine="auto", profile="persian", language="fa",
                                       max_results=min(max_results, 10), research_id=rid))
        accepted = 0
        for item in result.get("results", []):
            host = (urllib.parse.urlsplit(item.get("url") or "").hostname or "").lower()
            if not (host == domain or host.endswith("." + domain)):
                continue
            url = item["url"]
            if url in seen:
                continue
            seen.add(url)
            accepted += 1
            found.append(item | {"portal": source, "evidence_level": "search_snippet",
                                 "source_assessment": _rank_source(item, query)})
        attempts.append({"site": source, "site_domain": domain,
                         "search_engine_attempts": result.get("engine_attempts", []),
                         "accepted_results": accepted})
        if len(found) >= max_results:
            break
    return json.dumps({"ok": bool(found), "research_id": rid, "query": query,
                       "results": found[:max_results], "results_count": min(len(found), max_results),
                       "attempts": attempts, "portals_considered": selected,
                       "caution": "Only publicly indexed metadata/snippets. PDF or full text can be paid or blocked. Use web_read for accessible pages."},
                      ensure_ascii=False)


@mcp.tool()
def research_smart(query: str, profile: str = "auto", max_results: int = 10,
                   min_publication_year: int = 0, research_id: str = "") -> str:
    """Automatic free search with ordered engine fallback and source freshness flags.

    profile: auto, general, technical, academic, science, persian, patent, standards.
    Does not download pages, infer dates from snippets, or claim content verified.
    """
    if not isinstance(query, str) or not 2 <= len(query.strip()) <= 300:
        return json.dumps({"ok": False, "error": "Invalid query"}, ensure_ascii=False)
    if not isinstance(max_results, int) or not 1 <= max_results <= 20:
        return json.dumps({"ok": False, "error": "max_results must be 1-20"}, ensure_ascii=False)
    if not isinstance(min_publication_year, int) or not (min_publication_year == 0 or 1990 <= min_publication_year <= 2100):
        return json.dumps({"ok": False, "error": "Invalid min_publication_year"}, ensure_ascii=False)
    if profile not in set(PROFILES) | {"auto"}:
        return json.dumps({"ok": False, "error": "Invalid profile"}, ensure_ascii=False)
    if profile == "auto":
        low = query.lower()
        if re.search(r"[\u0600-\u06ff]", query) and any(t in low for t in ("مقاله", "پایان", "پژوهش", "نشریه", "سیویلیکا")):
            profile = "persian"
        elif any(t in low for t in ("patent", "اختراع", "پتنت")):
            profile = "patent"
        elif any(t in low for t in ("iec", "iso ", "standard", "استاندارد")):
            profile = "standards"
        elif any(t in low for t in ("github", "python", "code", "programming", "برنامه نویسی")):
            profile = "technical"
        elif any(t in low for t in ("paper", "arxiv", "research", "doi", "مقاله علمی")):
            profile = "academic"
        else:
            profile = "general"
    rid = _safe_rid(research_id)
    if profile == "persian":
        # Site-scoped discovery in Persian repositories. Limit sources to keep latency bounded.
        data = json.loads(persian_article_search(query, sources="civilica,sid,magiran,noormags,irandoc,ensani",
                                                 max_results=max_results, research_id=rid))
        items = data.get("results", [])
        attempts = data.get("attempts", [])
    else:
        # Search each relevant engine separately and stop once enough unique results arrive.
        sequence = PROFILES[profile]
        items, attempts, seen = [], [], set()
        for engine in sequence:
            raw = _run_search(query, engine, "en" if not re.search(r"[\u0600-\u06ff]", query) else "fa")
            accepted = 0
            for src in (raw.get("results") or []):
                if not isinstance(src, dict):
                    continue
                url = str(src.get("url") or "")
                if not url.startswith(("https://", "http://")) or url in seen:
                    continue
                seen.add(url)
                accepted += 1
                item = {"title": str(src.get("title") or "")[:300], "url": url[:2000],
                        "snippet": str(src.get("content") or "")[:900],
                        "publishedDate": src.get("publishedDate"),
                        "engines": src.get("engines") or ([src["engine"]] if src.get("engine") else [engine])}
                items.append(item)
                if len(items) >= max_results:
                    break
            attempts.append({"engine": engine, "raw_result_count": len(raw.get("results") or []),
                             "accepted": accepted, "error": raw.get("_error"),
                             "unresponsive_engines": raw.get("unresponsive_engines") or []})
            if len(items) >= max_results:
                break
        items = items[:max_results]
    for item in items:
        item["source_assessment"] = _rank_source(item, query, min_publication_year)
    rid = _audit_event("search", rid, query=query, engines=sorted({e for x in items for e in x.get("engines", [])}),
                       found=sum(a.get("raw_result_count", 0) for a in attempts) if profile != "persian" else len(items),
                       returned=len(items), urls=[x["url"] for x in items], success=bool(items),
                       error=json.dumps(attempts, ensure_ascii=False)[:600])
    return json.dumps({"ok": bool(items), "research_id": rid, "profile": profile,
                       "query": query, "results_count": len(items), "results": items,
                       "engine_attempts": attempts, "min_publication_year": min_publication_year,
                       "caution": "Metadata date is not verified unless web_read confirms it. Rankings measure topical overlap only; snippets cannot validate technical claims."},
                      ensure_ascii=False)


# Metadata links are discovery, never evidence of downloaded or verified full text.
_DOI_RE = re.compile(r"10\.\d{4,9}/[^\s<>\"'?#]+", re.I)

def _normalize_doi(value: str) -> str:
    value = str(value or "").strip()
    if value.lower().startswith("doi:"):
        value = value[4:]
    if value.lower().startswith(("https://doi.org/", "http://doi.org/")):
        value = urllib.parse.urlsplit(value).path.lstrip("/")
    else:
        value = urllib.parse.unquote(value)
    match = _DOI_RE.search(value)
    return match.group(0).rstrip(".,;)") if match else ""


def _metadata_json(url: str) -> dict:
    """Read a strictly public HTTPS JSON metadata endpoint, max 1 MB."""
    final, ctype, charset, body = _fetch_public(url, max_bytes=1_000_000, redirects=2, allow_json=True)
    if ctype != "application/json":
        raise ValueError("Metadata response was not JSON: " + ctype)
    data = json.loads(body.decode(charset, errors="strict"))
    if not isinstance(data, dict):
        raise ValueError("Unexpected metadata JSON object")
    return data


def _candidate(url: str, source: str, kind: str) -> dict | None:
    if not isinstance(url, str) or not url.startswith("https://") or len(url) > 2000:
        return None
    parsed = urllib.parse.urlsplit(url)
    if not parsed.hostname or parsed.username or parsed.password:
        return None
    return {"url": url, "discovery_source": source, "candidate_kind": kind,
            "evidence_level": "metadata_link_not_read", "access_verified": False}


def _pii_from_url(value: str) -> str:
    """Extract an Elsevier PII identifier, never interpret it as a DOI."""
    try:
        parsed = urllib.parse.urlsplit(value)
        if parsed.hostname not in {"linkinghub.elsevier.com", "www.sciencedirect.com", "sciencedirect.com"}:
            return ""
        match = re.search(r"/(?:pii|retrieve/pii)/([A-Za-z0-9]{10,35})(?:/|$)", parsed.path)
        return match.group(1) if match else ""
    except (TypeError, ValueError):
        return ""


def _find_identifier_hints(pii: str, research_id: str) -> tuple[list, list]:
    """Search public indexes by exact PII; hits are clues, not verified identity."""
    hints, attempts = [], []
    for engine in ("duckduckgo", "bing"):
        try:
            data = _run_search('"' + pii + '"', engine, "en")
            hits = data.get("results") or []
            attempts.append({"engine": engine, "found": len(hits), "error": data.get("_error")})
            kept = []
            for result in hits[:6]:
                if not isinstance(result, dict):
                    continue
                url = str(result.get("url") or "")[:2000]
                title = str(result.get("title") or "")[:350]
                snippet = str(result.get("content") or result.get("snippet") or "")[:650]
                # Some engines ignore quotation marks: require literal PII in hit.
                if pii.lower() not in (url + " " + title + " " + snippet).lower():
                    continue
                possible_dois = sorted(set(_DOI_RE.findall(url + " " + title + " " + snippet)))[:5]
                kept.append({"url": url, "title": title, "snippet": snippet,
                             "possible_dois_unverified": possible_dois,
                             "evidence_level": "search_snippet_unverified"})
                hints.append(kept[-1])
            _audit_event("search", research_id, query='"' + pii + '"', engines=[engine],
                         found=len(hits), returned=len(kept), urls=[r["url"] for r in kept],
                         success=bool(kept), evidence="search_snippet",
                         error=str(data.get("_error") or "")[:250])
            if hints:
                break
        except Exception as exc:
            attempts.append({"engine": engine, "error": f"{type(exc).__name__}: {exc}"[:250]})
    return hints[:8], attempts


def _title_similarity(a: str, b: str) -> float:
    """Conservative word-set overlap; title matches are only candidates."""
    words = lambda x: set(re.findall(r"[\w]+", x.casefold(), re.UNICODE)) - {"the", "and", "of", "for", "in", "a", "to"}
    left, right = words(a), words(b)
    return round(2 * len(left & right) / max(1, len(left) + len(right)), 3)


def _crossref_title_hints(title: str) -> tuple[list, str | None]:
    """Crossref public bibliographic lookup; never treat fuzzy match as confirmed DOI."""
    try:
        params = urllib.parse.urlencode({"query.bibliographic": title[:250], "rows": 4,
                                         "select": "DOI,title,type,published"})
        body = _metadata_json("https://api.crossref.org/works?" + params)
        items = (body.get("message") or {}).get("items") or []
        matches = []
        for item in items:
            if not isinstance(item, dict):
                continue
            names = item.get("title") or []
            name = str(names[0]) if isinstance(names, list) and names else ""
            score = _title_similarity(title, name)
            if score < 0.7:
                continue
            matches.append({"doi_unverified": item.get("DOI"), "title": name[:350],
                            "title_similarity": score, "record_type": item.get("type"),
                            "evidence_level": "crossref_title_match_unverified"})
        return matches, None
    except Exception as exc:
        return [], f"{type(exc).__name__}: {exc}"[:300]


@mcp.tool()
def scholarly_resolve(doi_or_url: str, title: str = "", research_id: str = "") -> str:
    """Find legal open-access article locations via free Crossref and OpenAlex metadata.

    Input: DOI (e.g. 10.1234/abc), doi.org link, article URL, or title.
    A publisher URL without DOI requires a supplied title for SearXNG discovery.
    Returns unverified candidate links; use web_read separately for any claims.
    No paywall bypass, API keys, or paid services.
    """
    if not isinstance(doi_or_url, str) or not 2 <= len(doi_or_url.strip()) <= 2048:
        return json.dumps({"ok": False, "error": "doi_or_url must be 2-2048 chars"})
    if not isinstance(title, str) or len(title) > 350:
        return json.dumps({"ok": False, "error": "title too long"})
    rid = _safe_rid(research_id)
    doi = _normalize_doi(doi_or_url)
    errors = []
    metadata = {"doi": doi or None, "title": None, "publication_year": None, "abstract": None, "abstract_evidence": None}
    candidates = []
    seen = set()
    identifier_hints = []
    identifier_attempts = []
    title_matches = []
    def add(url, source, kind):
        c = _candidate(url, source, kind)
        if c and c["url"] not in seen:
            seen.add(c["url"])
            candidates.append(c)
    if doi:
        encoded = urllib.parse.quote(doi, safe="/")
        try:
            msg = _metadata_json("https://api.crossref.org/works/" + encoded).get("message") or {}
            if isinstance(msg, dict):
                titles = msg.get("title") or []
                if isinstance(titles, list) and titles:
                    metadata["title"] = str(titles[0])[:350]
                dates = msg.get("published") or msg.get("issued") or {}
                parts = dates.get("date-parts") or []
                if parts and parts[0] and isinstance(parts[0][0], int):
                    metadata["publication_year"] = parts[0][0]
                abstr = msg.get("abstract")
                if isinstance(abstr, str) and abstr.strip():
                    parser = _PageText()
                    parser.feed(abstr)
                    metadata["abstract"] = re.sub(r"\s+", " ", " ".join(parser.parts)).strip()[:5000]
                    metadata["abstract_evidence"] = "publisher_deposited_abstract_metadata"
                add(msg.get("URL"), "crossref", "doi_landing_page")
                for link in (msg.get("link") or [])[:12]:
                    if isinstance(link, dict) and "open-access" in str(link.get("intended-application", "")):
                        add(link.get("URL"), "crossref", "possible_open_copy")
        except Exception as exc:
            errors.append({"source": "crossref", "error": f"{type(exc).__name__}: {exc}"[:350]})
        try:
            oa = _metadata_json("https://api.openalex.org/works/doi:" + urllib.parse.quote(doi, safe="/"))
            if not metadata["title"]:
                metadata["title"] = str(oa.get("title") or "")[:350] or None
            if not metadata["publication_year"] and isinstance(oa.get("publication_year"), int):
                metadata["publication_year"] = oa["publication_year"]
            for loc in ([oa.get("best_oa_location"), oa.get("primary_location")] + (oa.get("locations") or [])[:20]):
                if not isinstance(loc, dict) or not loc.get("is_oa"):
                    continue
                add(loc.get("pdf_url"), "openalex", "reported_open_pdf")
                add(loc.get("landing_page_url"), "openalex", "reported_open_landing_page")
            add((oa.get("open_access") or {}).get("oa_url"), "openalex", "reported_oa_url")
        except Exception as exc:
            errors.append({"source": "openalex", "error": f"{type(exc).__name__}: {exc}"[:350]})
    else:
        # A PII URL is not a DOI. Search public index for the exact identifier
        # and return *unverified* clues. Never silently assign a DOI to a PII.
        pii = _pii_from_url(doi_or_url)
        if pii:
            identifier_hints, identifier_attempts = _find_identifier_hints(pii, rid)
            if not identifier_hints:
                errors.append({"source": "identifier", "error": "No indexed match for exact Elsevier PII; DOI remains unknown."})
        else:
            errors.append({"source": "identifier", "error": "No DOI in input; supply an exact title or DOI."})
        if title.strip():
            title_matches, title_error = _crossref_title_hints(title.strip())
            if title_error:
                errors.append({"source": "crossref_bibliographic", "error": title_error})
    lookup_title = title.strip() or (metadata.get("title") or "")
    attempts = []
    if lookup_title and len(candidates) < 3:
        # Public indexed discovery only; never promote these to verified open-access.
        for engine in ("duckduckgo", "bing"):
            try:
                raw = _run_search('"' + lookup_title[:180] + '" (site:arxiv.org OR site:hal.science OR site:repository)', engine, "en")
                attempts.append({"engine": engine, "returned": len(raw.get("results") or []), "error": raw.get("_error")})
                for item in (raw.get("results") or [])[:8]:
                    if isinstance(item, dict):
                        found_url = item.get("url")
                        if not isinstance(found_url, str):
                            continue
                        found_host = (urllib.parse.urlsplit(found_url).hostname or "").lower()
                        # Do not present publisher/linking-hub pages as open-copy candidates.
                        if found_host in {"linkinghub.elsevier.com", "www.sciencedirect.com", "sciencedirect.com"}:
                            continue
                        add(found_url, "searxng:" + engine, "search_result_unverified")
                if len(candidates) >= 3:
                    break
            except Exception as exc:
                attempts.append({"engine": engine, "error": str(exc)[:250]})
    rid = _audit_event("resolve", rid, query=(doi or lookup_title or doi_or_url)[:500],
                       engines=[a["engine"] for a in attempts], found=len(candidates),
                       returned=len(candidates), urls=[c["url"] for c in candidates],
                       success=bool(candidates or identifier_hints or title_matches), evidence="metadata_links_only",
                       error=json.dumps(errors, ensure_ascii=False)[:600])
    return json.dumps({"ok": bool(candidates or identifier_hints or title_matches), "research_id": rid,
                       "input": doi_or_url, "metadata": metadata,
                       "candidates": candidates[:15], "errors": errors,
                       "search_attempts": attempts,
                       "identifier_search_attempts": identifier_attempts,
                       "pii_identifier_hints_unverified": identifier_hints,
                       "crossref_title_matches_unverified": title_matches,
                       "next_step": "If no DOI was supplied, verify DOI/title against the source before calling scholarly_resolve again with that DOI; never assume a snippet match is exact.",
                       "notice": "All candidates are unverified links, not retrieved text. Read with web_read to establish page_text or pdf_text. Abstract is metadata only; copyright/access restrictions remain."},
                      ensure_ascii=False)


if __name__ == "__main__":
    import module_controller
    module_controller.manage(__file__)
    mcp.run(transport="stdio")
