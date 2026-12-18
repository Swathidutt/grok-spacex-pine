"""Offline tests for mcp_server.tools.domain and the domain rules (HTTP mocked)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

from mcp_server.tools import domain
from mcp_server.tools.domain import SourceError, check_domain, parse_host, registrable_domain
from mcp_server.tools.rules import evaluate


def _rdap_body(days_old: int) -> dict[str, Any]:
    reg = (datetime.now(timezone.utc) - timedelta(days=days_old)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"ldhName": "x", "events": [{"eventAction": "expiration", "eventDate": "2030-01-01T00:00:00Z"},
                                       {"eventAction": "registration", "eventDate": reg}]}


def _goplus_body(phishing: int = 0) -> dict[str, Any]:
    return {"code": 1, "message": "OK", "result": {"website_contract_security": [], "phishing_site": phishing}}


def _make_get(calls: list[tuple[str, str, dict]], *, age: dict[str, int] | None = None, phishing: set[str] = frozenset(),
              fail: set[str] = frozenset(), rdap_404: bool = False):
    """Fake domain._get: route by source, answer with real-looking httpx responses."""
    ages = age or {}

    async def fake(source: str, url: str, params: dict[str, Any] | None = None) -> httpx.Response:
        calls.append((source, url, dict(params or {})))
        if source in fail:
            raise SourceError(f"{source} timed out after 8s")
        if source == "rdap":
            name = url.rsplit("/", 1)[-1]
            if rdap_404 or name not in ages:
                return httpx.Response(404, json={"errorCode": 404})
            return httpx.Response(200, json=_rdap_body(ages[name]))
        if source == "goplus":
            host = params["url"].split("://", 1)[1]
            return httpx.Response(200, json=_goplus_body(1 if host in phishing else 0))
        raise AssertionError(source)

    return fake


def _rules(result: dict[str, Any]) -> list[str]:
    return [r.split(":")[0] for r in result["reasons"]]


# --- The three required cases -------------------------------------------------

@pytest.mark.anyio
async def test_official_uniswap_is_safe(monkeypatch):
    monkeypatch.setattr(domain, "_get", _make_get([], age={"uniswap.org": 2944}))
    facts = await check_domain("https://app.uniswap.org/swap")
    assert facts["ok"] and facts["is_official"] and facts["registrable_domain"] == "uniswap.org"
    assert facts["domain_age_days"] == 2944 and facts["on_phishing_list"] is False
    assert evaluate(facts) == {"ok": True, "verdict": "SAFE", "reasons": []}


@pytest.mark.anyio
async def test_fake_uniswap_airdrop_is_danger(monkeypatch):
    monkeypatch.setattr(domain, "_get", _make_get([], age={"uniswap-airdrop-claim.xyz": 3}))
    facts = await check_domain("https://uniswap-airdrop-claim.xyz/claim")
    assert facts["lookalike_of"] == "uniswap.org" and facts["lookalike_signals"] == ["brand_name"]
    r = evaluate(facts)
    assert r["verdict"] == "DANGER"
    assert _rules(r) == ["BRAND_LOOKALIKE", "NEW_DOMAIN"]


@pytest.mark.anyio
async def test_three_day_old_unknown_domain_is_caution(monkeypatch):
    monkeypatch.setattr(domain, "_get", _make_get([], age={"frosty-rewards.com": 3}))
    facts = await check_domain("frosty-rewards.com")
    assert facts["domain_age_days"] == 3 and facts["lookalike_of"] is None
    r = evaluate(facts)
    assert r["verdict"] == "CAUTION" and _rules(r) == ["NEW_DOMAIN"]


# --- Other rules ---------------------------------------------------------------

@pytest.mark.anyio
async def test_known_phishing_site_is_danger(monkeypatch):
    monkeypatch.setattr(domain, "_get", _make_get([], age={"claim-now.io": 400}, phishing={"claim-now.io"}))
    r = evaluate(await check_domain("https://claim-now.io"))
    assert r["verdict"] == "DANGER" and _rules(r) == ["PHISHING_SITE"]


@pytest.mark.anyio
async def test_punycode_homoglyph_is_danger_and_flags_punycode(monkeypatch):
    monkeypatch.setattr(domain, "_get", _make_get([], age={"xn--etamask-sig.io": 400}))
    facts = await check_domain("https://мetamask.io")  # Cyrillic м
    assert facts["domain"] == "xn--etamask-sig.io" and facts["unicode_domain"] == "мetamask.io"
    assert facts["is_punycode"] and facts["lookalike_of"] == "metamask.io"
    assert _rules(evaluate(facts)) == ["BRAND_LOOKALIKE", "PUNYCODE"]


@pytest.mark.anyio
async def test_missing_source_is_caution_never_safe(monkeypatch):
    monkeypatch.setattr(domain, "_get", _make_get([], age={"uniswap.org": 2944}, fail={"goplus"}))
    facts = await check_domain("uniswap.org")
    assert facts["missing_sources"] == ["goplus"] and "timed out" in facts["errors"]["goplus"]
    r = evaluate(facts)
    assert r["verdict"] == "CAUTION" and _rules(r) == ["DATA_MISSING"]


@pytest.mark.anyio
async def test_rdap_404_counts_as_missing(monkeypatch):
    monkeypatch.setattr(domain, "_get", _make_get([], rdap_404=True))
    facts = await check_domain("never-registered-pine.com")
    assert facts["missing_sources"] == ["rdap"] and facts["domain_age_days"] is None
    assert evaluate(facts)["verdict"] == "CAUTION"


def test_young_domain_boundary():
    base = {"ok": True, "url": "x.com", "domain": "x.com", "sources": ["rdap", "goplus"], "missing_sources": []}
    assert evaluate({**base, "domain_age_days": 29})["verdict"] == "CAUTION"
    assert evaluate({**base, "domain_age_days": 30})["verdict"] == "SAFE"


def test_failed_check_domain_is_caution():
    assert evaluate({"ok": False, "url": "", "error": "url is empty"})["verdict"] == "CAUTION"


# --- Lookalike signals ------------------------------------------------------------

@pytest.mark.parametrize(
    "url, lookalike_of, signal",
    [
        ("un1swap.org", "uniswap.org", "digit_swap"),
        ("0pensea.io", "opensea.io", "digit_swap"),
        ("m3tamask.io", "metamask.io", "digit_swap"),
        ("coinbase-support.com", "coinbase.com", "brand_name"),
        ("trezor.io.wallet-check.net", "trezor.io", "brand_name"),  # brand in a subdomain
        ("https://Claim.MetaMask.io.evil.com:8443/x", "metamask.io", "brand_name"),
    ],
)
def test_lookalikes(url, lookalike_of, signal):
    ascii_host, unicode_host = parse_host(url)
    r = domain.lookalike_signals(ascii_host, unicode_host)
    assert r["lookalike_of"] == lookalike_of and signal in r["lookalike_signals"]


@pytest.mark.parametrize("url", ["metamask.io", "app.uniswap.org", "www.binance.com", "binance.us", "ledger.com", "example.com"])
def test_official_and_unrelated_domains_are_not_lookalikes(url):
    r = domain.lookalike_signals(*parse_host(url))
    assert r["lookalike_of"] is None and r["lookalike_signals"] == []


# --- Parsing -----------------------------------------------------------------------

@pytest.mark.parametrize(
    "url, host",
    [
        ("https://app.uniswap.org/swap?a=1#x", "app.uniswap.org"),
        ("http://UNISWAP.ORG.", "uniswap.org"),
        ("uniswap.org/path", "uniswap.org"),
        ("https://user:pw@uniswap.org:443/", "uniswap.org"),
        ("xn--etamask-sig.io", "xn--etamask-sig.io"),
    ],
)
def test_parse_host(url, host):
    assert parse_host(url)[0] == host


@pytest.mark.parametrize("url", ["", "   ", "not a url", "1.2.3.4", "https://[::1]/", "http://exa mple.com"])
def test_parse_host_rejects(url):
    with pytest.raises(ValueError):
        parse_host(url)


@pytest.mark.anyio
async def test_bad_url_returns_ok_false():
    r = await check_domain("1.2.3.4")
    assert r["ok"] is False and "IP" in r["error"]


def test_registrable_domain():
    assert registrable_domain("a.b.uniswap.org") == "uniswap.org"
    assert registrable_domain("www.bbc.co.uk") == "bbc.co.uk"


# --- Cache -----------------------------------------------------------------------

@pytest.mark.anyio
async def test_cache_reuses_answers_and_skips_failures(monkeypatch):
    calls: list = []
    monkeypatch.setattr(domain, "_get", _make_get(calls, age={"uniswap.org": 2944}, fail={"goplus"}))
    await check_domain("uniswap.org")
    await check_domain("https://uniswap.org/")
    sources = [c[0] for c in calls]
    assert sources.count("rdap") == 1 and sources.count("goplus") == 2


@pytest.mark.anyio
async def test_rdap_uses_registrable_domain(monkeypatch):
    calls: list = []
    monkeypatch.setattr(domain, "_get", _make_get(calls, age={"uniswap.org": 2944}))
    await check_domain("https://app.uniswap.org")
    rdap_url = next(url for src, url, _ in calls if src == "rdap")
    assert rdap_url == "https://rdap.org/domain/uniswap.org"
