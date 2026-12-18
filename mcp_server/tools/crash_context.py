"""gather_crash_context: when an asset/portfolio drops ≥ threshold, scrape X + news via Olostep.

Returns raw source snippets (not advice). The voice model (Mazed Percept-1) turns them into a calm explanation.
"""

from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote_plus

import httpx

from mcp_server import config

# Match monitor.rules.CRASH_THRESHOLD_PCT magnitude by default (absolute %).
DEFAULT_LOSS_THRESHOLD_PCT = 5.0
MAX_SNIPPET_CHARS = 1800  # keep voice-tool payloads small
OLOSTEP_URL = "https://api.olostep.com/v1/scrapes"
SCRAPE_TIMEOUT_S = 35.0
# Overall budget for all scrapes together. Whatever finished by then is returned and the
# rest are cancelled. Keep it under the voice agent's CRASH_CONTEXT_TIMEOUT_S (20 s).
SCRAPE_DEADLINE_S = 17.0


class CrashContextError(Exception):
    pass


def _clip(text: str | None, limit: int = MAX_SNIPPET_CHARS) -> str:
    if not text:
        return ""
    text = re.sub(r"\n{3,}", "\n\n", text.strip())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _source_urls(asset: str, change_24h_pct: float | None) -> list[dict[str, str]]:
    """Public search/news URLs Olostep can scrape (no login required where possible)."""
    label = asset.strip().upper() or "crypto"
    move = "price"
    if change_24h_pct is not None and change_24h_pct < 0:
        move = "depeg" if label in {"USDC", "USDT", "DAI", "USDE"} else "crash"
    q_x = f"{label} {move} OR {label} price"
    q_news = f"{label} {move}"
    return [
        {
            "platform": "x",
            "label": "X search (live)",
            "url": f"https://x.com/search?q={quote_plus(q_x)}&src=typed_query&f=live",
        },
        {
            "platform": "news",
            "label": "Google News RSS",
            "url": f"https://news.google.com/rss/search?q={quote_plus(q_news)}&hl=en-US&gl=US&ceid=US:en",
        },
        {
            "platform": "news",
            "label": "Cointelegraph search",
            "url": f"https://cointelegraph.com/search?query={quote_plus(label)}",
        },
    ]


async def _olostep_scrape(url: str) -> dict[str, Any]:
    key = config.OLOSTEP_API_KEY
    if not key:
        raise CrashContextError("OLOSTEP_API_KEY is not set")

    payload = {
        "url_to_scrape": url,
        "formats": ["markdown", "text"],
        "wait_before_scraping": 1500,
        "remove_images": True,
    }
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    async with httpx.AsyncClient(timeout=SCRAPE_TIMEOUT_S) as client:
        resp = await client.post(OLOSTEP_URL, headers=headers, json=payload)
    if resp.status_code == 401:
        raise CrashContextError("Olostep unauthorized — check OLOSTEP_API_KEY")
    if resp.status_code == 429:
        raise CrashContextError("Olostep rate limit / credits exhausted")
    if resp.status_code >= 400:
        raise CrashContextError(f"Olostep HTTP {resp.status_code}: {resp.text[:240]}")

    data = resp.json() if resp.content else {}
    result = data.get("result") or {}
    markdown = result.get("markdown_content") or ""
    text = result.get("text_content") or ""
    body = _clip(markdown or text)
    if not body:
        raise CrashContextError("empty scrape (login wall, soft block, or no extractable text)")
    return {
        "scrape_id": data.get("id"),
        "snippet": body,
        "chars": len(body),
        "page_metadata": result.get("page_metadata"),
    }


async def _scrape_one(spec: dict[str, str]) -> dict[str, Any]:
    scraped = await _olostep_scrape(spec["url"])
    return {
        "platform": spec["platform"],
        "label": spec["label"],
        "url": spec["url"],
        "scrape_id": scraped.get("scrape_id"),
        "snippet": scraped["snippet"],
    }


def _cache_path(key: str):
    safe = re.sub(r"[^a-zA-Z0-9_.-]", "_", key)[:120]
    return config.CACHE_DIR / "crash_context" / f"{safe}.json"


def _read_cache(key: str) -> dict[str, Any] | None:
    path = _cache_path(key)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def _write_cache(key: str, payload: dict[str, Any]) -> None:
    path = _cache_path(key)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2))
    except OSError:
        pass


async def gather_crash_context(
    asset: str,
    change_24h_pct: float | None = None,
    portfolio_loss_pct: float | None = None,
    threshold_pct: float = DEFAULT_LOSS_THRESHOLD_PCT,
    force: bool = False,
) -> dict[str, Any]:
    """Scrape X + crypto news via Olostep when a drop exceeds the threshold.

    Call this after the monitor (or get_price) shows a meaningful loss. Pine uses
    the returned snippets to explain *what people and outlets are saying* — not
    to give buy/hold/sell advice.

    Args:
        asset: Ticker, e.g. "USDC" or "ETH".
        change_24h_pct: 24h price change from get_price (negative = down).
        portfolio_loss_pct: Optional portfolio mark-to-market loss % (negative or positive magnitude).
        threshold_pct: Absolute % that triggers scraping. Default 5.0.
        force: If true, scrape even when below threshold (demo / tests).

    Returns sources with platform, url, and a markdown/text snippet. On failure
    returns {"ok": false, "error": ...}. Never invents causes — only scraped text.
    """
    asset = (asset or "").strip()
    if not asset:
        return {"ok": False, "error": "asset is empty"}

    try:
        threshold = abs(float(threshold_pct))
    except (TypeError, ValueError):
        return {"ok": False, "asset": asset, "error": "threshold_pct must be a number"}

    scores: list[float] = []
    for raw in (change_24h_pct, portfolio_loss_pct):
        if raw is None:
            continue
        try:
            scores.append(abs(float(raw)))
        except (TypeError, ValueError):
            return {"ok": False, "asset": asset, "error": "change/loss percent must be a number"}

    worst = max(scores) if scores else 0.0
    triggered = force or worst >= threshold
    if not triggered:
        return {
            "ok": True,
            "asset": asset.upper(),
            "triggered": False,
            "threshold_pct": threshold,
            "observed_loss_pct": worst,
            "change_24h_pct": change_24h_pct,
            "portfolio_loss_pct": portfolio_loss_pct,
            "sources": [],
            "note": f"Loss {worst:.2f}% is below the {threshold:.1f}% scrape threshold — skipped Olostep.",
            "source": "rules",
        }

    if not config.OLOSTEP_API_KEY:
        return {
            "ok": False,
            "asset": asset.upper(),
            "triggered": True,
            "error": "OLOSTEP_API_KEY missing — add it to .env (promo GRKOLO50K on olostep.com/dashboard/plans)",
        }

    cache_key = f"{asset.upper()}_{worst:.1f}_{threshold:.1f}"
    if config.DEMO_MODE == "replay":
        cached = _read_cache(cache_key)
        if cached:
            return {**cached, "source": "cache", "stale": False}

    specs = _source_urls(asset, change_24h_pct)
    tasks = [asyncio.create_task(_scrape_one(s)) for s in specs]
    try:
        _, pending = await asyncio.wait(tasks, timeout=SCRAPE_DEADLINE_S)
    finally:
        for task in tasks:  # past the deadline, or the caller cancelled us: stop the stragglers
            if not task.done():
                task.cancel()
    sources_out: list[dict[str, Any]] = []
    errors: list[str] = []
    timed_out = 0
    for spec, task in zip(specs, tasks):
        if task in pending:
            timed_out += 1
            errors.append(f"{spec['label']}: no answer within {SCRAPE_DEADLINE_S:g}s")
            continue
        exc = task.exception()
        if exc is not None:
            errors.append(f"{spec['label']}: {str(exc) or type(exc).__name__}")
            continue
        sources_out.append(task.result())

    if not sources_out:
        cached = _read_cache(cache_key)
        if cached:
            return {**cached, "source": "cache", "stale": True, "warning": "; ".join(errors) or "all scrapes failed"}
        return {
            "ok": False,
            "asset": asset.upper(),
            "triggered": True,
            "error": "; ".join(errors) or "Olostep returned no usable content",
        }

    payload = {
        "ok": True,
        "asset": asset.upper(),
        "triggered": True,
        "threshold_pct": threshold,
        "observed_loss_pct": worst,
        "change_24h_pct": change_24h_pct,
        "portfolio_loss_pct": portfolio_loss_pct,
        "sources": sources_out,
        "errors": errors,
        "partial": timed_out > 0,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "note": (
            "Snippets are scraped public pages (X search + news). "
            "Quote them; do not invent causes; never say buy/hold/sell."
        ),
        "source": "olostep-live",
        "stale": False,
    }
    _write_cache(cache_key, payload)
    return payload
