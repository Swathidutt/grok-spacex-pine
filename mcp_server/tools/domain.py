"""check_domain: safety facts about a website. Facts only, no verdict.

Sources, called in parallel (60 s file cache; failures listed in missing_sources):
- RDAP (rdap.org, redirects to the registry): registration date -> domain_age_days
- GoPlus phishing_site: is the URL on GoPlus's phishing list?
Local checks, no network: punycode / homoglyphs, digits swapped for letters, and
well-known crypto brand names inside a domain that isn't the brand's official one.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import re
import time
import unicodedata
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

import httpx

from mcp_server import config

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

CACHE_TTL_S = 60.0
RDAP_URL = "https://rdap.org/domain/{domain}"
GOPLUS_PHISHING_URL = "https://api.gopluslabs.io/api/v1/phishing_site"
SOURCES = ("rdap", "goplus")

# Brand -> official registrable domains. A brand name in any other domain is a lookalike.
OFFICIAL_DOMAINS: dict[str, tuple[str, ...]] = {
    "metamask": ("metamask.io",),
    "uniswap": ("uniswap.org",),
    "binance": ("binance.com", "binance.us"),
    "coinbase": ("coinbase.com",),
    "ledger": ("ledger.com",),
    "trezor": ("trezor.io",),
    "opensea": ("opensea.io",),
    "aave": ("aave.com",),
}

# Look-alike characters -> the letter they imitate.
# "1" can stand for "l" or "i", so both readings are tried.
_DIGIT_SWAPS = (
    str.maketrans({"0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b", "9": "g"}),
    str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b", "9": "g"}),
)
_HOMOGLYPHS = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j",
    "ѕ": "s", "ԁ": "d", "ӏ": "l", "ɡ": "g", "ı": "i", "ո": "n", "ս": "u",
    "м": "m", "к": "k", "т": "t", "в": "b", "н": "h", "ԝ": "w", "ɑ": "a", "ℓ": "l",
})

# Two-part public suffixes common enough to matter here (no full public-suffix list).
_TWO_PART_SUFFIXES = {
    "co.uk", "org.uk", "ac.uk", "com.au", "net.au", "co.jp", "co.kr", "com.br", "com.cn",
    "co.in", "co.nz", "com.mx", "com.tr", "co.za", "com.sg", "com.hk",
}


class SourceError(Exception):
    """A data source failed; the message is safe to show."""


# --- Parsing ----------------------------------------------------------------

def parse_host(url: str) -> tuple[str, str]:
    """Return (ascii_host, unicode_host) for a URL or bare domain. Raises ValueError."""
    raw = str(url).strip()
    if not raw:
        raise ValueError("url is empty")
    if "://" not in raw:
        raw = "http://" + raw
    try:
        host = urlsplit(raw).hostname or ""
    except ValueError as exc:
        raise ValueError(f"can't parse url ({exc})") from None
    host = host.strip(".").lower()
    if not host or "." not in host:
        raise ValueError("no domain name found in url")
    try:
        ipaddress.ip_address(host)
        raise ValueError("IP addresses aren't supported; give a domain name")
    except ValueError as exc:
        if "IP addresses" in str(exc):
            raise
    try:
        ascii_host = ".".join(_to_ascii(label) for label in host.split("."))
        unicode_host = ".".join(_to_unicode(label) for label in ascii_host.split("."))
    except UnicodeError:
        raise ValueError("domain has invalid characters") from None
    if not re.fullmatch(r"[a-z0-9.-]+", ascii_host):
        raise ValueError("domain has invalid characters")
    return ascii_host, unicode_host


def _to_ascii(label: str) -> str:
    return label if label.isascii() else "xn--" + label.encode("punycode").decode("ascii")


def _to_unicode(label: str) -> str:
    if label.startswith("xn--"):
        try:
            return label[4:].encode("ascii").decode("punycode")
        except UnicodeError:
            return label
    return label


def registrable_domain(host: str) -> str:
    labels = host.split(".")
    n = 3 if ".".join(labels[-2:]) in _TWO_PART_SUFFIXES and len(labels) >= 3 else 2
    return ".".join(labels[-n:])


# --- Lookalike signals (local) -----------------------------------------------

def _skeleton(text: str) -> str:
    """Fold accents and homoglyphs to plain ASCII letters."""
    text = text.translate(_HOMOGLYPHS)
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


def lookalike_signals(ascii_host: str, unicode_host: str) -> dict[str, Any]:
    reg = registrable_domain(ascii_host)
    is_punycode = any(label.startswith("xn--") for label in ascii_host.split("."))
    official_brand = next((b for b, doms in OFFICIAL_DOMAINS.items() if reg in doms), None)

    plain = unicode_host.replace(".", " ").replace("-", " ")
    skeleton = _skeleton(plain)
    unswapped = [skeleton.translate(table) for table in _DIGIT_SWAPS]

    signals: list[str] = []
    brand = lookalike_of = None
    if official_brand is None:
        for name, domains in OFFICIAL_DOMAINS.items():
            if name in plain:
                signal = "brand_name"
            elif name in skeleton:
                signal = "homoglyph"
            elif any(name in variant for variant in unswapped):
                signal = "digit_swap"
            else:
                continue
            brand, lookalike_of = name, domains[0]
            signals.append(signal)
            break
    if is_punycode:
        signals.append("punycode")
    return {
        "is_punycode": is_punycode,
        "is_official": official_brand is not None,
        "official_brand": official_brand,
        "brand": brand,
        "lookalike_of": lookalike_of,
        "lookalike_signals": signals,
    }


# --- Sources -----------------------------------------------------------------

async def _get(source: str, url: str, params: dict[str, Any] | None = None) -> httpx.Response:
    try:
        async with httpx.AsyncClient(timeout=config.HTTP_TIMEOUT_S, follow_redirects=True) as client:
            return await client.get(url, params=params, headers={"accept": "application/json, application/rdap+json"})
    except httpx.TimeoutException:
        raise SourceError(f"{source} timed out after {config.HTTP_TIMEOUT_S:g}s") from None
    except httpx.HTTPError as exc:
        raise SourceError(f"{source} request failed ({type(exc).__name__})") from None


def _json(source: str, resp: httpx.Response) -> Any:
    if resp.status_code == 429:
        raise SourceError(f"{source} rate limit hit (HTTP 429)")
    if resp.status_code >= 400:
        raise SourceError(f"{source} returned HTTP {resp.status_code}")
    try:
        return resp.json()
    except ValueError:
        raise SourceError(f"{source} returned a response that isn't JSON") from None


async def _rdap(domain: str) -> dict[str, Any]:
    resp = await _get("rdap", RDAP_URL.format(domain=domain))
    if resp.status_code == 404:
        raise SourceError("rdap has no record for this domain (unregistered, or its registry has no RDAP)")
    data = _json("rdap", resp)
    events = data.get("events") if isinstance(data, dict) else None
    reg = next((e.get("eventDate") for e in events or [] if e.get("eventAction") == "registration"), None)
    if not reg:
        raise SourceError("rdap record has no registration date")
    try:
        registered = datetime.fromisoformat(reg.replace("Z", "+00:00"))
    except ValueError:
        raise SourceError("rdap registration date isn't readable") from None
    if registered.tzinfo is None:
        registered = registered.replace(tzinfo=timezone.utc)
    age = (datetime.now(timezone.utc) - registered).total_seconds() / 86_400
    return {"registered_at": registered.isoformat(), "domain_age_days": max(0, int(age))}


async def _goplus(url: str) -> dict[str, Any]:
    data = _json("goplus", await _get("goplus", GOPLUS_PHISHING_URL, {"url": url}))
    if not isinstance(data, dict) or data.get("code") != 1 or not isinstance(data.get("result"), dict):
        msg = data.get("message") if isinstance(data, dict) else None
        raise SourceError(f"goplus error: {msg or 'unexpected response'}")
    flag = data["result"].get("phishing_site")
    if flag not in (0, 1, "0", "1"):
        raise SourceError("goplus didn't say whether this is a phishing site")
    return {"on_phishing_list": str(flag) == "1"}


# --- Cache (same file style as prices.py) ------------------------------------

def _cache_path(key: str):
    safe = re.sub(r"[^a-zA-Z0-9_.-]", "_", key)
    return config.CACHE_DIR / "domain" / f"{safe}.json"


def _read_cache(key: str) -> dict[str, Any] | None:
    path = _cache_path(key)
    if not path.exists():
        return None
    try:
        entry = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    if time.time() - entry.get("cached_at", 0) >= CACHE_TTL_S:
        return None
    return entry.get("facts")


def _write_cache(key: str, facts: dict[str, Any]) -> None:
    path = _cache_path(key)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"cached_at": time.time(), "facts": facts}, indent=2))
    except OSError:
        pass


async def _cached(key: str, fetch) -> dict[str, Any]:
    cached = _read_cache(key)
    if cached is not None:
        return cached
    facts = await fetch()
    _write_cache(key, facts)
    return facts


# --- Tool --------------------------------------------------------------------

async def check_domain(url: str) -> dict[str, Any]:
    """Collect safety facts about a website or domain (facts only, no verdict).

    Use when the user mentions, types or shows a website: a claim/airdrop page, a wallet
    connect prompt, a link from a DM. url: a full URL or a bare domain. Returns the
    domain, its age (RDAP), whether it's on GoPlus's phishing list, and lookalike
    signals (punycode, digits swapped for letters, a brand such as uniswap or metamask
    in a domain that isn't the official one). Pass the result to risk_verdict.
    """
    try:
        ascii_host, unicode_host = parse_host(url)
    except ValueError as exc:
        return {"ok": False, "url": url, "error": str(exc)}

    reg = registrable_domain(ascii_host)
    local = lookalike_signals(ascii_host, unicode_host)
    page_url = f"https://{ascii_host}"
    results = await asyncio.gather(
        _cached(f"rdap_{reg}", lambda: _rdap(reg)),
        _cached(f"goplus_{ascii_host}", lambda: _goplus(page_url)),
        return_exceptions=True,
    )

    facts: dict[str, Any] = {}
    sources: list[str] = []
    errors: dict[str, str] = {}
    for src, result in zip(SOURCES, results):
        if isinstance(result, SourceError):
            errors[src] = str(result)
        elif isinstance(result, Exception):
            errors[src] = f"{src} failed ({type(result).__name__})"
        else:
            facts.update(result)
            sources.append(src)

    return {
        "ok": True,
        "url": url,
        "domain": ascii_host,
        "unicode_domain": unicode_host if unicode_host != ascii_host else None,
        "registrable_domain": reg,
        "on_phishing_list": facts.get("on_phishing_list"),
        "domain_age_days": facts.get("domain_age_days"),
        "registered_at": facts.get("registered_at"),
        **local,
        "sources": sources,
        "missing_sources": [s for s in SOURCES if s not in sources],
        "errors": errors,
        "source": "+".join(["lookalike-rules", *sources]),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
