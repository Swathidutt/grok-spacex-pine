"""Deterministic risk rules: check_token_risk or check_domain facts in, SAFE / CAUTION / DANGER out.

Pure function: no network, no LLM, same facts -> same verdict and reasons.
Each reason is "RULE_NAME: plain text". Any DANGER rule wins over CAUTION.
A missing data source is at least CAUTION (DATA_MISSING), so an outage is never SAFE.
"""

from __future__ import annotations

from typing import Any

# --- Thresholds (tune here) -------------------------------------------------
TAX_DANGER_PCT = 30.0
TAX_CAUTION_PCT = 10.0
LIQUIDITY_DANGER_USD = 10_000
LIQUIDITY_CAUTION_USD = 50_000
NEW_PAIR_DAYS = 7
NEW_DOMAIN_DAYS = 30

SAFE, CAUTION, DANGER = "SAFE", "CAUTION", "DANGER"
SOURCES = ("goplus", "dexscreener", "etherscan")
DOMAIN_SOURCES = ("rdap", "goplus")

# Issuer-native USDT/USDC (bridged copies such as USDC.e are not listed).
# Key: (chain name as check_token_risk returns it, lowercase address).
CENTRALLY_ISSUED: dict[tuple[str, str], str] = {
    ("ethereum", "0xdac17f958d2ee523a2206206994597c13d831ec7"): "USDT",
    ("ethereum", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"): "USDC",
    ("bsc", "0x55d398326f99059ff775485246999027b3197955"): "USDT",
    ("bsc", "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d"): "USDC",
    ("polygon", "0xc2132d05d31c914a87c6611c10748aeb04b58e8f"): "USDT",
    ("polygon", "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"): "USDC",
    ("base", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"): "USDC",
    ("arbitrum", "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9"): "USDT",
    ("arbitrum", "0xaf88d065e77c8cc2239327c5edb3a432268e5831"): "USDC",
    ("optimism", "0x94b008aa00579c1307b0ef2c499ad98a8ce58e58"): "USDT",
    ("optimism", "0x0b2c639c533813f4aa9d7837caf62653d097ff85"): "USDC",
    ("avalanche", "0x9702230a8ea53601f5cd2dc00fdbc13d4df4a8c7"): "USDT",
    ("avalanche", "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e"): "USDC",
}
# Owner/issuer powers. Honeypot, can't-sell, tax and liquidity rules are NOT in
# this set, so they still apply to allowlisted tokens.
OWNER_CONTROL_RULES = {"OWNER_CAN_RECLAIM", "OWNER_CAN_CHANGE_BALANCE", "HIDDEN_OWNER", "MINTABLE"}
CENTRALLY_ISSUED_REASON = "CENTRALLY_ISSUED: issuer can freeze or change balances"

Finding = tuple[str, str, str]  # (level, RULE_NAME, text)


def _missing_sources(facts: dict[str, Any], expected: tuple[str, ...] = SOURCES) -> list[str]:
    if facts.get("ok") is False:
        return list(expected)
    if isinstance(facts.get("missing_sources"), list):
        return [s for s in expected if s in facts["missing_sources"]]
    if isinstance(facts.get("sources"), list):
        return [s for s in expected if s not in facts["sources"]]
    return list(expected)


def _num(facts: dict[str, Any], key: str) -> float | None:
    value = facts.get(key)
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _findings(facts: dict[str, Any], missing: list[str]) -> list[Finding]:
    out: list[Finding] = []
    add = lambda level, rule, text: out.append((level, rule, text))  # noqa: E731

    if facts.get("honeypot") is True:
        add(DANGER, "HONEYPOT", "flagged as a honeypot: you may be able to buy but not sell")
    if facts.get("cannot_sell_all") is True:
        add(DANGER, "CANNOT_SELL_ALL", "holders can't sell all of their tokens")
    if facts.get("owner_can_reclaim") is True:
        add(DANGER, "OWNER_CAN_RECLAIM", "the owner can take back control of the contract")
    if facts.get("owner_can_change_balance") is True:
        add(DANGER, "OWNER_CAN_CHANGE_BALANCE", "the owner can change anyone's balance")
    if facts.get("hidden_owner") is True:
        add(DANGER, "HIDDEN_OWNER", "the contract has a hidden owner")
    if facts.get("owner_can_mint") is True:
        add(CAUTION, "MINTABLE", "new tokens can be minted, diluting holders")

    for side in ("buy", "sell"):
        tax = _num(facts, f"{side}_tax_pct")
        if tax is not None and tax >= TAX_DANGER_PCT:
            add(DANGER, f"HIGH_{side.upper()}_TAX", f"{side} tax is {tax:g}%")
        elif tax is not None and tax >= TAX_CAUTION_PCT:
            add(CAUTION, f"HIGH_{side.upper()}_TAX", f"{side} tax is {tax:g}%")

    if "dexscreener" not in missing:
        liq = _num(facts, "liquidity_usd")
        if facts.get("pairs_found") == 0:
            add(DANGER, "LOW_LIQUIDITY", "no trading pair found on any DEX")
        elif liq is None:
            pass
        elif liq < LIQUIDITY_DANGER_USD:
            add(DANGER, "LOW_LIQUIDITY", f"only ${liq:,.0f} of liquidity")
        elif liq < LIQUIDITY_CAUTION_USD:
            add(CAUTION, "LOW_LIQUIDITY", f"only ${liq:,.0f} of liquidity")
        age = _num(facts, "pair_age_days")
        if age is not None and age < NEW_PAIR_DAYS:
            add(CAUTION, "NEW_PAIR", f"trading pair is only {age:g} days old")

    unverified = facts.get("contract_verified") is False or (
        "contract_verified" not in facts and facts.get("goplus_open_source") is False
    )
    if unverified:
        add(CAUTION, "UNVERIFIED_CONTRACT", "source code isn't published, so nobody can check it")

    for src in missing:
        add(CAUTION, "DATA_MISSING", f"couldn't get {src} data, so this can't be called safe")
    return out


def is_centrally_issued(facts: dict[str, Any]) -> bool:
    key = (str(facts.get("chain", "")).strip().lower(), str(facts.get("address", "")).strip().lower())
    return key in CENTRALLY_ISSUED


def is_domain_facts(facts: dict[str, Any]) -> bool:
    """check_domain output has a domain/url and no token address."""
    return "address" not in facts and ("domain" in facts or "url" in facts)


def _domain_findings(facts: dict[str, Any]) -> list[Finding]:
    out: list[Finding] = []
    if facts.get("on_phishing_list") is True:
        out.append((DANGER, "PHISHING_SITE", "this site is on GoPlus's phishing list"))
    if facts.get("lookalike_of") and not facts.get("is_official"):
        out.append((DANGER, "BRAND_LOOKALIKE", f"looks like {facts['lookalike_of']} but isn't the official site"))
    age = _num(facts, "domain_age_days")
    if age is not None and age < NEW_DOMAIN_DAYS:
        out.append((CAUTION, "NEW_DOMAIN", f"domain was registered only {age:g} days ago"))
    if facts.get("is_punycode") is True:
        out.append((CAUTION, "PUNYCODE", "domain uses non-Latin characters that can imitate other letters"))
    for src in _missing_sources(facts, DOMAIN_SOURCES):
        out.append((CAUTION, "DATA_MISSING", f"couldn't get {src} data, so this can't be called safe"))
    return out


def _verdict(findings: list[Finding]) -> dict[str, Any]:
    dangers = [f for f in findings if f[0] == DANGER]
    cautions = [f for f in findings if f[0] == CAUTION]
    verdict = DANGER if dangers else CAUTION if cautions else SAFE
    reasons = [
        CENTRALLY_ISSUED_REASON if rule == "CENTRALLY_ISSUED" else f"{rule}: {text}"
        for _, rule, text in dangers + cautions
    ]
    return {"ok": True, "verdict": verdict, "reasons": reasons}


def evaluate(facts: dict[str, Any]) -> dict[str, Any]:
    """Return {"ok": True, "verdict": SAFE|CAUTION|DANGER, "reasons": ["RULE: text", ...]}.

    Accepts check_token_risk or check_domain output.
    """
    if not isinstance(facts, dict):
        facts = {}
    if is_domain_facts(facts):
        return _verdict(_domain_findings(facts))
    findings = _findings(facts, _missing_sources(facts))

    if is_centrally_issued(facts) and any(rule in OWNER_CONTROL_RULES for _, rule, _ in findings):
        findings = [f for f in findings if f[1] not in OWNER_CONTROL_RULES]
        findings.append((CAUTION, "CENTRALLY_ISSUED", ""))
    return _verdict(findings)
