"""Deterministic event rules: decide whether a price reading is a market event.

Pure functions, no network and no LLM. The monitor uses these to decide when Pine
should call the user; the agent only explains what the rules decided.
"""

from __future__ import annotations

from typing import Any

STABLECOINS = {"USDC", "USDT", "DAI", "USDE", "FRAX"}
DEPEG_THRESHOLD = 0.97      # stablecoin below this (in USD) is a depeg
CRASH_THRESHOLD_PCT = -15.0  # 24h change at or below this is a crash

NONE, DEPEG, CRASH = "NONE", "DEPEG", "CRASH"


def classify_event(reading: dict[str, Any]) -> dict[str, Any]:
    """Classify one get_price result.

    Returns {"event": "DEPEG" | "CRASH" | "NONE", "asset", "price", "change_24h_pct", "reasons": [...]}.
    Same input always gives the same output.
    """
    asset = str(reading.get("asset") or "").upper()
    price = reading.get("price")
    change = reading.get("change_24h_pct")
    result = {"event": NONE, "asset": asset, "price": price, "change_24h_pct": change, "reasons": []}

    if not reading.get("ok") or price is None:
        result["reasons"].append("no usable price reading")
        return result

    vs = str(reading.get("vs_currency") or "usd").lower()
    if asset in STABLECOINS and vs == "usd" and price < DEPEG_THRESHOLD:
        result["event"] = DEPEG
        result["reasons"].append(f"{asset} at {price:.4f} USD is below the {DEPEG_THRESHOLD} peg threshold")

    if change is not None and change <= CRASH_THRESHOLD_PCT:
        if result["event"] == NONE:
            result["event"] = CRASH
        result["reasons"].append(f"{asset} moved {change:.1f}% in 24h (crash threshold {CRASH_THRESHOLD_PCT:.0f}%)")

    return result
