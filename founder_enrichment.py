"""Founder X-handle and email enrichment: website, free discovery, Hunter, Tomba, Apollo/Lusha."""

from __future__ import annotations

import json
import os
import re
from difflib import SequenceMatcher
from urllib.parse import unquote, urljoin, urlparse

HUNTER_API_KEY = os.environ.get("HUNTER_API_KEY")
TOMBA_API_KEY = os.environ.get("TOMBA_API_KEY")
TOMBA_SECRET_KEY = os.environ.get("TOMBA_SECRET_KEY")
APOLLO_API_KEY = os.environ.get("APOLLO_API_KEY")
LUSHA_API_KEY = os.environ.get("LUSHA_API_KEY")

FETCH_HEADERS = {"User-Agent": "founder-sourcing-pipeline/1.0 (+personal weekly research script)"}
FETCH_TIMEOUT = 8
WEBSITE_SUBPATHS = ("", "/about", "/team", "/company", "/contact", "/about-us", "/our-team")

X_PROFILE_URL_RE = re.compile(
    r"https?://(?:www\.)?(?:twitter|x)\.com/([A-Za-z0-9_]{1,15})(?:/)?(?:\?|#|$)",
    re.IGNORECASE,
)
X_HANDLE_AT_RE = re.compile(r"(?<![\w/@])@([A-Za-z0-9_]{1,15})\b")
X_RESERVED = frozenset(
    {
        "home",
        "search",
        "hashtag",
        "i",
        "intent",
        "share",
        "wix",
        "privacy",
        "tos",
        "explore",
        "settings",
        "login",
        "signup",
    }
)

GITHUB_TWITTER_META_RE = re.compile(
    r'<meta[^>]+name=["\']twitter:site["\'][^>]+content=["\']@?([A-Za-z0-9_]{1,15})["\']',
    re.IGNORECASE,
)
GITHUB_PROFILE_TWITTER_RE = re.compile(
    r'twitter_username["\s:]+["\']([A-Za-z0-9_]{1,15})["\']',
    re.IGNORECASE,
)

_MIN_NAME_SIM_FOR_X = 0.45
_MIN_NAME_SIM_STRICT = 0.62
_CONTEXT_VERIFICATION_MIN_SCORE = 50.0

_enrichment_cache: dict[tuple[str, str], dict] = {}


def split_name(full_name: str) -> tuple[str, str]:
    parts = [p for p in (full_name or "").split() if p]
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], parts[-1]


def normalize_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    return " ".join(text.split())


def company_root(startup: str) -> str:
    generic = {"app", "ai", "inc", "corp", "solutions", "labs", "technologies", "hq", "co"}
    tokens = [t for t in re.split(r"\s+", (startup or "").strip()) if t.lower() not in generic]
    return " ".join(tokens) if tokens else (startup or "").strip()


def x_handle_to_url(handle: str) -> str:
    h = (handle or "").strip().lstrip("@").lower()
    if not h or h in X_RESERVED:
        return ""
    return f"https://x.com/{h}"


def x_url_to_handle(url: str) -> str:
    if not url:
        return ""
    m = X_PROFILE_URL_RE.match(url.strip())
    if m:
        return m.group(1).lower()
    m = re.match(
        r"^https?://(?:www\.)?(?:twitter|x)\.com/([A-Za-z0-9_]{1,15})/?$",
        url.strip(),
        re.IGNORECASE,
    )
    return m.group(1).lower() if m else ""


def x_slug_name_match_score(handle: str, founder_name: str) -> float:
    handle_norm = re.sub(r"[\d_]+", " ", (handle or "").lower()).replace("-", " ").strip()
    name_norm = normalize_text(founder_name).lower()
    if not handle_norm or not name_norm:
        return 0.0
    full = SequenceMatcher(None, name_norm, handle_norm).ratio()
    first, last = split_name(founder_name)
    parts = []
    if first:
        parts.append(first.lower())
    if last:
        parts.append(last.lower())
    token_best = 0.0
    for part in parts:
        if len(part) < 2:
            continue
        if part in handle_norm:
            token_best = max(token_best, 0.75)
        token_best = max(token_best, SequenceMatcher(None, part, handle_norm).ratio())
    return max(full, token_best)


def is_company_x_handle(
    handle: str,
    startup: str,
    company_handles: set[str] | None = None,
    founder_name: str = "",
) -> bool:
    h = (handle or "").lower().lstrip("@")
    if not h:
        return True
    company_handles = company_handles or set()
    if h in company_handles:
        return True
    compact = re.sub(r"[^a-z0-9]", "", company_root(startup).lower())
    handle_compact = re.sub(r"[^a-z0-9]", "", h)
    if not compact or len(compact) < 4:
        return False
    if compact == handle_compact:
        return True
    if compact in handle_compact and x_slug_name_match_score(h, founder_name) < 0.4:
        return True
    startup_tokens = [t for t in re.split(r"[^a-z0-9]+", company_root(startup).lower()) if len(t) >= 4]
    if (
        startup_tokens
        and all(tok in handle_compact for tok in startup_tokens[:2])
        and x_slug_name_match_score(h, founder_name) < 0.4
    ):
        return True
    return False


def _context_mentions_founder(context: str, founder_name: str) -> bool:
    ctx = normalize_text(context).lower()
    first, last = split_name(founder_name)
    if first and first.lower() in ctx and (not last or last.lower() in ctx):
        return True
    return normalize_text(founder_name).lower() in ctx


def _context_mentions_startup(context: str, startup: str) -> bool:
    root = company_root(startup).lower()
    return bool(root and root in normalize_text(context).lower())


def score_x_verification(
    handle: str,
    founder_name: str,
    startup: str,
    context: str,
    company_handles: set[str],
) -> float:
    if is_company_x_handle(handle, startup, company_handles, founder_name):
        return 0.0
    name_sim = x_slug_name_match_score(handle, founder_name)
    score = name_sim * 45
    if _context_mentions_startup(context, startup):
        score += 25
    if _context_mentions_founder(context, founder_name):
        score += 20
    if name_sim >= _MIN_NAME_SIM_STRICT:
        score += 10
    return round(score, 1)


def verify_x_handle(
    handle: str,
    founder_name: str,
    startup: str,
    context: str = "",
    company_handles: set[str] | None = None,
) -> bool:
    company_handles = company_handles or set()
    h = (handle or "").lower().lstrip("@")
    if not h or h in X_RESERVED:
        return False
    return score_x_verification(h, founder_name, startup, context, company_handles) >= _CONTEXT_VERIFICATION_MIN_SCORE


def extract_company_x_handles(html: str) -> set[str]:
    found = set()
    for m in X_PROFILE_URL_RE.finditer(html or ""):
        found.add(m.group(1).lower())
    for block in re.findall(r"<script[^>]+type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>", html or "", re.I | re.S):
        try:
            data = json.loads(block.strip())
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            same = item.get("sameAs") or []
            if isinstance(same, str):
                same = [same]
            for url in same:
                if isinstance(url, str):
                    h = x_url_to_handle(url)
                    if h:
                        found.add(h)
    return {h for h in found if h not in X_RESERVED}


def extract_founder_x_from_html(
    html: str,
    founder_name: str,
    startup: str,
    company_handles: set[str] | None = None,
) -> list[dict]:
    """Return verified handles with scores from a page chunk."""
    company_handles = company_handles or extract_company_x_handles(html)
    candidates: dict[str, tuple[float, str]] = {}

    def consider(handle: str, context: str) -> None:
        h = handle.lower().lstrip("@")
        if h in X_RESERVED:
            return
        score = score_x_verification(h, founder_name, startup, context, company_handles)
        if score < _CONTEXT_VERIFICATION_MIN_SCORE:
            return
        prev = candidates.get(h)
        if not prev or score > prev[0]:
            candidates[h] = (score, context[:400])

    for m in X_PROFILE_URL_RE.finditer(html or ""):
        start = max(0, m.start() - 350)
        end = min(len(html), m.end() + 350)
        consider(m.group(1), html[start:end])

    first, last = split_name(founder_name)
    if first:
        for m in re.finditer(
            rf"({re.escape(first)}[\s\S]{{0,200}}?(?:twitter|x)\.com/([A-Za-z0-9_]+))",
            html or "",
            re.IGNORECASE,
        ):
            consider(m.group(2), m.group(1))
        if last:
            pattern = (
                rf"({re.escape(first)}[^\n<]{{0,80}}{re.escape(last)}[^\n<]{{0,120}}"
                rf"(?:twitter|x)\.com/([A-Za-z0-9_]+))"
            )
            for m in re.finditer(pattern, html or "", re.IGNORECASE):
                consider(m.group(2), m.group(1))

    ranked = sorted(
        ({"handle": h, "score": s, "context": ctx} for h, (s, ctx) in candidates.items()),
        key=lambda c: c["score"],
        reverse=True,
    )
    return ranked


def default_http_get(url: str, timeout: float = FETCH_TIMEOUT) -> tuple[int, str]:
    import requests

    resp = requests.get(url, headers=FETCH_HEADERS, timeout=timeout, allow_redirects=True)
    return resp.status_code, resp.text


def fetch_website_html_pages(base_url: str, http_get=default_http_get) -> list[tuple[str, str]]:
    if not base_url:
        return []
    parsed = urlparse(base_url if "://" in base_url else f"https://{base_url}")
    if not parsed.netloc:
        return []
    origin = f"{parsed.scheme or 'https'}://{parsed.netloc}"
    pages: list[tuple[str, str]] = []
    seen_urls = set()
    for path in WEBSITE_SUBPATHS:
        url = origin if not path else urljoin(origin + "/", path.lstrip("/"))
        if url in seen_urls:
            continue
        seen_urls.add(url)
        try:
            status, body = http_get(url)
            if status == 200 and body and len(body) > 80:
                pages.append((url, body))
        except Exception:
            continue
        if len(pages) >= 4:
            break
    return pages


def discover_x_from_website(
    website: str,
    founder_name: str,
    startup: str,
    http_get=default_http_get,
) -> list[str]:
    pages = fetch_website_html_pages(website, http_get=http_get)
    if not pages:
        return []
    all_company: set[str] = set()
    for _, html in pages:
        all_company |= extract_company_x_handles(html)

    best: dict[str, float] = {}
    for _, html in pages:
        for hit in extract_founder_x_from_html(html, founder_name, startup, all_company):
            h = hit["handle"]
            best[h] = max(best.get(h, 0), hit["score"])
    ranked = sorted(best.items(), key=lambda x: x[1], reverse=True)
    return [x_handle_to_url(h) for h, _ in ranked[:2]]


def discover_x_from_free_sources(
    founder_name: str,
    startup: str,
    raw_news: str | None,
    linkedin_urls: list[str],
    search_structured,
    search_general,
    http_get=default_http_get,
) -> list[str]:
    """Tavily X-targeted search, article text, and GitHub twitter_username."""
    company_handles: set[str] = set()
    verified: dict[str, float] = {}

    def absorb(handle: str, context: str) -> None:
        if verify_x_handle(handle, founder_name, startup, context, company_handles):
            h = handle.lower().lstrip("@")
            score = score_x_verification(h, founder_name, startup, context, company_handles)
            verified[h] = max(verified.get(h, 0), score)

    if raw_news:
        for hit in extract_founder_x_from_html(raw_news, founder_name, startup, company_handles):
            absorb(hit["handle"], hit["context"])

    queries = [
        f'site:x.com "{founder_name}" "{startup}"',
        f'site:twitter.com "{founder_name}" {company_root(startup)}',
        f'"{founder_name}" co-founder {company_root(startup)} twitter',
    ]
    for q in queries:
        try:
            for row in search_structured(q, include_domains=["x.com", "twitter.com"], max_results=5):
                url = row.get("url", "")
                content = row.get("content", "")
                h = x_url_to_handle(url)
                if h:
                    absorb(h, content or url)
                for m in X_PROFILE_URL_RE.finditer(content or ""):
                    absorb(m.group(1), content)
        except Exception:
            continue

    for linkedin_url in linkedin_urls or []:
        try:
            results = search_general(f'"{founder_name}" github {company_root(startup)}', max_results=3)
            for m in GITHUB_PROFILE_TWITTER_RE.finditer(results or ""):
                absorb(m.group(1), results)
            for m in GITHUB_TWITTER_META_RE.finditer(results or ""):
                absorb(m.group(1), results)
        except Exception:
            pass
        try:
            gh_hits = search_structured(
                f'"{founder_name}" site:github.com twitter_username',
                include_domains=["github.com"],
                max_results=3,
            )
            for row in gh_hits:
                text = (row.get("content") or "") + " " + row.get("url", "")
                for m in GITHUB_PROFILE_TWITTER_RE.finditer(text):
                    absorb(m.group(1), text)
        except Exception:
            pass

    ranked = sorted(verified.items(), key=lambda x: x[1], reverse=True)
    return [x_handle_to_url(h) for h, _ in ranked[:2]]


def _website_domain(website: str | None) -> str:
    if not website:
        return ""
    host = urlparse(website).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def linkedin_handle_from_url(url: str) -> str:
    match = re.search(r"linkedin\.com/in/([^/?#]+)", url or "", re.IGNORECASE)
    return unquote(match.group(1)) if match else ""


def _twitter_from_provider_field(
    twitter_field: str | None,
    founder_name: str,
    startup: str,
    context: str = "",
) -> str | None:
    if not twitter_field or not str(twitter_field).strip():
        return None
    raw = str(twitter_field).strip()
    handle = x_url_to_handle(raw) if raw.startswith("http") else raw.lstrip("@").lower()
    if not handle or handle in X_RESERVED:
        return None
    if verify_x_handle(handle, founder_name, startup, context, set()):
        return x_handle_to_url(handle)
    if x_slug_name_match_score(handle, founder_name) >= _MIN_NAME_SIM_FOR_X:
        return x_handle_to_url(handle)
    return None


def _apply_provider_to_contacts(
    provider: dict,
    *,
    need_x: bool,
    need_email: bool,
    email: str,
    x_urls: list[str],
) -> tuple[bool, bool, str, list[str], bool]:
    """Returns updated need flags, email, x_urls, and whether provider contributed."""
    used = False
    if need_email and provider.get("email"):
        email = provider["email"]
        need_email = False
        used = True
    if need_x and provider.get("x_url"):
        x_urls = _dedupe_x_urls(x_urls + [provider["x_url"]])
        need_x = False
        used = True
    return need_x, need_email, email, x_urls, used


def hunter_enrich_person(
    founder_name: str,
    startup: str,
    website: str | None,
    linkedin_urls: list[str] | None,
    api_key: str | None = None,
    http_get=None,
) -> dict:
    key = api_key or HUNTER_API_KEY
    if not key:
        return {}
    first, last = split_name(founder_name)
    domain = _website_domain(website)
    params: dict[str, str] = {"api_key": key}
    if domain and first and last:
        params["domain"] = domain
        params["first_name"] = first
        params["last_name"] = last
    elif linkedin_urls and linkedin_handle_from_url(linkedin_urls[0]):
        params["linkedin_handle"] = linkedin_handle_from_url(linkedin_urls[0])
        if first:
            params["first_name"] = first
        if last:
            params["last_name"] = last
    elif startup and first and last:
        params["company"] = startup
        params["first_name"] = first
        params["last_name"] = last
    else:
        return {}

    if http_get is None:
        import requests

        def http_get(url, **kwargs):
            return requests.get(url, **kwargs)

    try:
        resp = http_get("https://api.hunter.io/v2/email-finder", params=params, timeout=20)
        if resp.status_code in (401, 403, 429):
            return {}
        if resp.status_code == 404:
            return {}
        resp.raise_for_status()
        data = resp.json().get("data") or {}
    except Exception:
        return {}

    out: dict = {}
    addr = (data.get("email") or "").strip()
    if addr and "@" in addr:
        out["email"] = addr
    full_name = f"{data.get('first_name', '')} {data.get('last_name', '')}".strip()
    x_url = _twitter_from_provider_field(
        data.get("twitter"),
        founder_name,
        startup,
        full_name or founder_name,
    )
    if x_url:
        out["x_url"] = x_url
    return out


def tomba_enrich_person(
    founder_name: str,
    startup: str,
    website: str | None,
    api_key: str | None = None,
    secret_key: str | None = None,
    http_get=None,
) -> dict:
    key = api_key or TOMBA_API_KEY
    secret = secret_key or TOMBA_SECRET_KEY
    if not key or not secret:
        return {}
    first, last = split_name(founder_name)
    domain = _website_domain(website)
    if not domain or not first or not last:
        return {}

    if http_get is None:
        import requests

        def http_get(url, **kwargs):
            return requests.get(url, **kwargs)

    try:
        resp = http_get(
            "https://api.tomba.io/v1/email-finder",
            params={"domain": domain, "first_name": first, "last_name": last},
            headers={"X-Tomba-Key": key, "X-Tomba-Secret": secret},
            timeout=20,
        )
        if resp.status_code in (401, 403, 429, 402):
            return {}
        if resp.status_code == 404:
            return {}
        resp.raise_for_status()
        data = resp.json().get("data") or {}
    except Exception:
        return {}

    out: dict = {}
    addr = (data.get("email") or "").strip()
    if addr and "@" in addr:
        out["email"] = addr
    context = (data.get("full_name") or founder_name) + " " + (data.get("company") or startup)
    x_url = _twitter_from_provider_field(data.get("twitter"), founder_name, startup, context)
    if x_url:
        out["x_url"] = x_url
    return out


def apollo_enrich_person(
    founder_name: str,
    startup: str,
    website: str | None,
    linkedin_urls: list[str] | None,
    api_key: str | None = None,
    http_post=None,
) -> dict:
    key = api_key or APOLLO_API_KEY
    if not key:
        return {}
    first, last = split_name(founder_name)
    params = {}
    if first:
        params["first_name"] = first
    if last:
        params["last_name"] = last
    if startup:
        params["organization_name"] = startup
    domain = _website_domain(website)
    if domain:
        params["domain"] = domain
    if linkedin_urls:
        params["linkedin_url"] = linkedin_urls[0]

    if http_post is None:
        import requests

        def http_post(url, **kwargs):
            return requests.post(url, **kwargs)

    try:
        resp = http_post(
            "https://api.apollo.io/api/v1/people/match",
            params=params,
            headers={"Content-Type": "application/json", "x-api-key": key},
            timeout=20,
        )
        if resp.status_code in (401, 403, 429):
            return {}
        resp.raise_for_status()
        person = resp.json().get("person") or {}
    except Exception:
        return {}

    out: dict = {}
    email = person.get("email")
    if email and isinstance(email, str) and "@" in email:
        out["email"] = email.strip()
    tw = person.get("twitter_url")
    if tw:
        h = x_url_to_handle(tw)
        if h and verify_x_handle(h, founder_name, startup, person.get("name") or "", set()):
            out["x_url"] = x_handle_to_url(h)
        elif h and x_slug_name_match_score(h, founder_name) >= _MIN_NAME_SIM_FOR_X:
            if _context_mentions_startup(str(person.get("organization") or ""), startup) or domain:
                out["x_url"] = x_handle_to_url(h)
    return out


def lusha_enrich_person(
    founder_name: str,
    startup: str,
    website: str | None,
    api_key: str | None = None,
    http_get=None,
) -> dict:
    key = api_key or LUSHA_API_KEY
    if not key:
        return {}
    first, last = split_name(founder_name)
    if not first or not last:
        return {}
    params = {
        "firstName": first,
        "lastName": last,
        "companyName": startup,
        "revealEmails": "true",
    }
    domain = _website_domain(website)
    if domain:
        params["companyDomain"] = domain

    if http_get is None:
        import requests

        def http_get(url, **kwargs):
            return requests.get(url, **kwargs)

    try:
        resp = http_get(
            "https://api.lusha.com/v2/person",
            params=params,
            headers={"api_key": key, "Accept": "application/json"},
            timeout=20,
        )
        if resp.status_code in (401, 403, 429):
            return {}
        resp.raise_for_status()
        payload = resp.json()
        contact = payload.get("contact") or {}
        data = payload.get("data") or contact.get("data") or {}
    except Exception:
        return {}

    out: dict = {}
    emails = data.get("emailAddresses") or []
    for item in emails:
        addr = (item.get("address") or item.get("email") or "").strip()
        if addr and "@" in addr:
            out["email"] = addr
            break
    social = data.get("socialLinks") or {}
    x_url = social.get("xUrl") or social.get("twitter")
    if x_url:
        h = x_url_to_handle(x_url)
        if h and (
            verify_x_handle(h, founder_name, startup, data.get("fullName") or "", set())
            or x_slug_name_match_score(h, founder_name) >= _MIN_NAME_SIM_STRICT
        ):
            out["x_url"] = x_handle_to_url(h)
    return out


def _dedupe_x_urls(urls: list[str]) -> list[str]:
    seen = set()
    out = []
    for url in urls:
        h = x_url_to_handle(url)
        if not h or h in seen:
            continue
        seen.add(h)
        canonical = x_handle_to_url(h)
        if canonical:
            out.append(canonical)
    return out


def run_founder_contact_waterfall(
    *,
    startup: str,
    founder_name: str,
    website: str | None,
    raw_news: str | None,
    existing_x: list[str] | None,
    existing_linkedin: list[str] | None,
    existing_email: str | None = None,
    search_structured=None,
    search_general=None,
    http_get=default_http_get,
    hunter_key: str | None = None,
    tomba_key: str | None = None,
    tomba_secret: str | None = None,
    apollo_key: str | None = None,
    lusha_key: str | None = None,
    use_cache: bool = True,
) -> dict:
    """Website -> free discovery -> Hunter -> Tomba -> Apollo -> Lusha. Never invents handles."""
    cache_key = (normalize_text(founder_name).lower(), normalize_text(startup).lower())
    if use_cache and cache_key in _enrichment_cache:
        cached = dict(_enrichment_cache[cache_key])
        if existing_x:
            cached["x_handle"] = _dedupe_x_urls(list(existing_x) + cached.get("x_handle", []))
        if existing_email and not cached.get("email"):
            cached["email"] = existing_email
        return cached

    x_urls = _dedupe_x_urls(list(existing_x or []))
    email = (existing_email or "").strip()
    sources: list[str] = []

    if not x_urls and website:
        found = discover_x_from_website(website, founder_name, startup, http_get=http_get)
        if found:
            x_urls = _dedupe_x_urls(x_urls + found)
            sources.append("website")

    if not x_urls and search_structured and search_general:
        found = discover_x_from_free_sources(
            founder_name,
            startup,
            raw_news,
            existing_linkedin or [],
            search_structured,
            search_general,
            http_get=http_get,
        )
        found = [u for u in found if u not in x_urls]
        if found:
            x_urls = _dedupe_x_urls(x_urls + found)
            sources.append("search")

    need_x = not x_urls
    need_email = not email

    if (need_x or need_email) and bool(hunter_key or HUNTER_API_KEY):
        hunter = hunter_enrich_person(
            founder_name,
            startup,
            website,
            existing_linkedin,
            api_key=hunter_key,
        )
        need_x, need_email, email, x_urls, used = _apply_provider_to_contacts(
            hunter, need_x=need_x, need_email=need_email, email=email, x_urls=x_urls
        )
        if used:
            sources.append("hunter")

    if (need_x or need_email) and bool(tomba_key or TOMBA_API_KEY) and bool(
        tomba_secret or TOMBA_SECRET_KEY
    ):
        tomba = tomba_enrich_person(
            founder_name,
            startup,
            website,
            api_key=tomba_key,
            secret_key=tomba_secret,
        )
        need_x, need_email, email, x_urls, used = _apply_provider_to_contacts(
            tomba, need_x=need_x, need_email=need_email, email=email, x_urls=x_urls
        )
        if used:
            sources.append("tomba")

    if (need_x or need_email) and bool(apollo_key or APOLLO_API_KEY):
        apollo = apollo_enrich_person(
            founder_name,
            startup,
            website,
            existing_linkedin,
            api_key=apollo_key,
        )
        need_x, need_email, email, x_urls, used = _apply_provider_to_contacts(
            apollo, need_x=need_x, need_email=need_email, email=email, x_urls=x_urls
        )
        if used:
            sources.append("apollo")

    if (need_x or need_email) and bool(lusha_key or LUSHA_API_KEY):
        lusha = lusha_enrich_person(founder_name, startup, website, api_key=lusha_key)
        need_x, need_email, email, x_urls, used = _apply_provider_to_contacts(
            lusha, need_x=need_x, need_email=need_email, email=email, x_urls=x_urls
        )
        if used:
            sources.append("lusha")

    result = {
        "x_handle": _dedupe_x_urls(x_urls),
        "email": email or None,
        "contact_sources": sources,
    }
    if use_cache:
        _enrichment_cache[cache_key] = dict(result)
    return result


def clear_enrichment_cache() -> None:
    _enrichment_cache.clear()