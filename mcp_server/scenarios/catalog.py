"""Demo catalog: 10 scenarios for the dashboard (synthetic, technically plausible).

Used by the web UI. Market scenarios can also fire the monitor crash hook.
"""

from __future__ import annotations

from typing import Any

# Lena's demo portfolio — public, read-only story numbers for the pitch.
BASE_PORTFOLIO = [
    {"asset": "ETH", "amount": 1.2, "label": "Ethereum"},
    {"asset": "USDC", "amount": 3200.0, "label": "USD Coin (Aave)"},
    {"asset": "USDT", "amount": 800.0, "label": "Tether"},
]

CATALOG: dict[str, dict[str, Any]] = {
    "crash": {
        "id": "crash",
        "title": "USDC depeg",
        "kind": "market",
        "blurb": "Stablecoin slips off the peg. Pine calls before you panic-sell.",
        "monitor_scenario": "usdc_depeg",
        "portfolio": BASE_PORTFOLIO,
        "situation": {
            "asset": "USDC",
            "price": 0.88,
            "change_24h_pct": -12.0,
            "exposure_usd": 3200.0,
            "event": "DEPEG",
        },
        "sources": [
            {
                "platform": "x",
                "handle": "@onchainalerts",
                "snippet": "USDC printing 0.88 on several CEXes. Circle statement pending. Not looking like a contract exploit — bank-reserve story circulating again.",
            },
            {
                "platform": "news",
                "label": "CoinDesk (demo replay)",
                "snippet": "Historical parallel: March 2023 USDC briefly depegged amid SVB exposure. On-chain USDC contract itself was not compromised.",
            },
        ],
        "ask_pine": "Explain the depeg calmly using price + these sources. No buy/sell advice.",
    },
    "eth_crash": {
        "id": "eth_crash",
        "title": "ETH −20% crash",
        "kind": "market",
        "blurb": "A sharp ETH drawdown hits the watched portfolio.",
        "monitor_scenario": "eth_crash",
        "portfolio": BASE_PORTFOLIO,
        "situation": {
            "asset": "ETH",
            "price": 1600.0,
            "change_24h_pct": -20.0,
            "exposure_usd": 1920.0,
            "event": "CRASH",
        },
        "sources": [
            {
                "platform": "x",
                "handle": "@ethdaily",
                "snippet": "ETH −18–22% across majors in the last session. Liquidations cascading on perps. No confirmed protocol exploit in the first hour.",
            },
            {
                "platform": "news",
                "label": "Cointelegraph (demo)",
                "snippet": "Broad risk-off move in crypto; ETH leading alts lower. Analysts distinguishing macro selloff from chain-level failure.",
            },
        ],
        "ask_pine": "Confirm the move with get_price, then gather_crash_context / quote sources.",
    },
    "honeypot": {
        "id": "honeypot",
        "title": "Honeypot token",
        "kind": "scam",
        "blurb": "FROSTY airdrop token — buy works, sell doesn't.",
        "monitor_scenario": None,
        "portfolio": BASE_PORTFOLIO,
        "situation": {
            "token": "FROSTY",
            "address": "0x1111111111111111111111111111111111111111",
            "expected_verdict": "DANGER",
            "reasons": ["HONEYPOT", "MINTABLE", "HIGH_SELL_TAX"],
        },
        "sources": [
            {
                "platform": "x",
                "handle": "@scamradar",
                "snippet": "New FROSTY claim sites spamming replies under airdrop posts. Multiple scanners flag can't-sell / honeypot.",
            },
            {
                "platform": "tool",
                "label": "check_token_risk",
                "snippet": "GoPlus-style flags: honeypot=true, owner can mint, sell tax ~99%.",
            },
        ],
        "ask_pine": "Run check_token_risk + risk_verdict on the FROSTY address. Speak DANGER with reasons.",
    },
    "fake_domain": {
        "id": "fake_domain",
        "title": "Fake airdrop site",
        "kind": "scam",
        "blurb": "uniswap-airdrop-claim.xyz — lookalike phishing domain.",
        "monitor_scenario": None,
        "portfolio": BASE_PORTFOLIO,
        "situation": {
            "url": "https://uniswap-airdrop-claim.xyz/claim",
            "expected_verdict": "DANGER",
            "reasons": ["BRAND_LOOKALIKE"],
        },
        "sources": [
            {
                "platform": "x",
                "handle": "@walletwatch",
                "snippet": "Phishing kit cloning Uniswap claim UX. Domain registered days ago. Do not connect wallet.",
            },
            {
                "platform": "tool",
                "label": "check_domain",
                "snippet": "lookalike_of=uniswap.org, brand_lookalike signals present.",
            },
        ],
        "ask_pine": "Run check_domain + risk_verdict. Warn before any signature.",
    },
    "usdt_caution": {
        "id": "usdt_caution",
        "title": "USDT — CAUTION",
        "kind": "risk",
        "blurb": "Issuer-native USDT: freeze/blacklist power → CAUTION, not DANGER.",
        "monitor_scenario": None,
        "portfolio": BASE_PORTFOLIO,
        "situation": {
            "token": "USDT",
            "address": "0xdAC17F958D2ee523a2206206994597C13D831ec7",
            "expected_verdict": "CAUTION",
            "reasons": ["CENTRALLY_ISSUED"],
        },
        "sources": [
            {
                "platform": "news",
                "label": "Issuer docs (demo)",
                "snippet": "Tether can freeze addresses. That is by design for issuer-native USDT — treat as CAUTION, not a honeypot.",
            }
        ],
        "ask_pine": "check_token_risk + risk_verdict → quote CAUTION / CENTRALLY_ISSUED.",
    },
    "usdc_safe": {
        "id": "usdc_safe",
        "title": "USDC — SAFE",
        "kind": "risk",
        "blurb": "Clean issuer-native USDC check for the happy path.",
        "monitor_scenario": None,
        "portfolio": BASE_PORTFOLIO,
        "situation": {
            "token": "USDC",
            "address": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
            "expected_verdict": "SAFE",
            "reasons": [],
        },
        "sources": [
            {
                "platform": "tool",
                "label": "risk_verdict",
                "snippet": "No DANGER/CAUTION rules fired on the demo fixture.",
            }
        ],
        "ask_pine": "Confirm SAFE with tools. Still no buy/hold advice.",
    },
    "official_domain_safe": {
        "id": "official_domain_safe",
        "title": "Official Uniswap",
        "kind": "risk",
        "blurb": "app.uniswap.org — known good domain.",
        "monitor_scenario": None,
        "portfolio": BASE_PORTFOLIO,
        "situation": {
            "url": "https://app.uniswap.org/swap",
            "expected_verdict": "SAFE",
        },
        "sources": [
            {
                "platform": "tool",
                "label": "check_domain",
                "snippet": "Matches official Uniswap host; no phishing / lookalike flags in demo.",
            }
        ],
        "ask_pine": "check_domain on the official URL; expect SAFE / no brand lookalike.",
    },
    "new_domain_caution": {
        "id": "new_domain_caution",
        "title": "Brand-new domain",
        "kind": "risk",
        "blurb": "frosty-rewards.com registered ~3 days ago → CAUTION.",
        "monitor_scenario": None,
        "portfolio": BASE_PORTFOLIO,
        "situation": {
            "url": "https://frosty-rewards.com",
            "expected_verdict": "CAUTION",
            "reasons": ["NEW_DOMAIN"],
        },
        "sources": [
            {
                "platform": "x",
                "handle": "@domaintells",
                "snippet": "frosty-rewards.com WHOIS age measured in days. High-risk for airdrop claims.",
            }
        ],
        "ask_pine": "check_domain → CAUTION because the domain is brand new.",
    },
    "low_liquidity_danger": {
        "id": "low_liquidity_danger",
        "title": "Thin liquidity pool",
        "kind": "risk",
        "blurb": "DEX pool under $10k liquidity → DANGER.",
        "monitor_scenario": None,
        "portfolio": BASE_PORTFOLIO,
        "situation": {
            "address": "0x2222222222222222222222222222222222222222",
            "liquidity_usd": 4200.0,
            "expected_verdict": "DANGER",
            "reasons": ["LOW_LIQUIDITY"],
        },
        "sources": [
            {
                "platform": "tool",
                "label": "DexScreener (demo)",
                "snippet": "Pair liquidity ~$4.2k. Exit risk is extreme even if the contract looks verified.",
            }
        ],
        "ask_pine": "check_token_risk + risk_verdict → DANGER / LOW_LIQUIDITY.",
    },
    "crash_context_skip": {
        "id": "crash_context_skip",
        "title": "Small dip — no scrape",
        "kind": "market",
        "blurb": "ETH −2% stays under the 5% Olostep threshold (saves credits).",
        "monitor_scenario": "eth_soft",
        "portfolio": BASE_PORTFOLIO,
        "situation": {
            "asset": "ETH",
            "change_24h_pct": -2.0,
            "event": "NONE",
            "scrape_triggered": False,
        },
        "sources": [
            {
                "platform": "tool",
                "label": "gather_crash_context",
                "snippet": "observed_loss_pct=2.0 under threshold_pct=5.0 → triggered=false, no Olostep call.",
            }
        ],
        "ask_pine": "Show that a tiny move does not burn scrape credits or invent a crisis.",
    },
}


def list_scenarios() -> list[dict[str, Any]]:
    return [
        {
            "id": s["id"],
            "title": s["title"],
            "kind": s["kind"],
            "blurb": s["blurb"],
            "has_monitor_hook": bool(s.get("monitor_scenario")),
        }
        for s in CATALOG.values()
    ]


def get_scenario(scenario_id: str) -> dict[str, Any] | None:
    return CATALOG.get(scenario_id)
