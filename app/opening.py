"""Deterministic Pine opening report from a demo brief / monitor incident.

Shared by the LiveKit agent (spoken) and the web dashboard (transcript).
No LiveKit/Mazed imports — safe for the web process.
"""

from __future__ import annotations

from typing import Any


def _fmt_pct(change: Any) -> str:
    try:
        n = float(change)
    except (TypeError, ValueError):
        return "a sharp move"
    sign = "+" if n > 0 else ""
    return f"{sign}{n:.0f} percent"


def _fmt_price(price: Any) -> str:
    try:
        n = float(price)
    except (TypeError, ValueError):
        return "an unusual level"
    if n < 2:
        return f"{n:.2f} dollars"
    return f"{n:,.0f} dollars"


def _first_snippet(sources: list[Any] | None) -> str | None:
    for src in sources or []:
        if not isinstance(src, dict):
            continue
        snip = (src.get("snippet") or "").strip()
        if snip:
            who = src.get("handle") or src.get("label") or src.get("platform") or "sources"
            short = snip if len(snip) <= 160 else snip[:157].rsplit(" ", 1)[0] + "…"
            return f"{who} says: {short}"
    return None


def opening_speech(brief: dict[str, Any] | None, incident: dict[str, Any] | None) -> str:
    """Exact words Pine should open with for the active scenario."""
    if brief:
        sit = brief.get("situation") or {}
        event = (sit.get("event") or brief.get("title") or "Alert").upper()
        asset = sit.get("asset") or sit.get("token") or "the asset"
        price = sit.get("price")
        change = sit.get("change_24h_pct")
        portfolio = brief.get("portfolio") or []
        hit = next((p for p in portfolio if isinstance(p, dict) and p.get("asset") == asset), None)
        exposure = sit.get("exposure_usd")
        if exposure is None and hit and hit.get("amount") is not None and price is not None:
            try:
                exposure = float(hit["amount"]) * float(price)
            except (TypeError, ValueError):
                exposure = None

        if event in {"CRASH", "DEPEG"} or brief.get("kind") == "market":
            lines = [
                f"Pine here — this is a demo alert. {asset} just printed a {event.lower()}: "
                f"about {_fmt_pct(change)} on the day, near {_fmt_price(price)}."
            ]
            if hit is not None:
                amt = hit.get("amount")
                lines.append(
                    f"On Lena's book that hits her {amt} {asset}"
                    + (f", roughly {_fmt_price(exposure)} of exposure." if exposure is not None else ".")
                )
            else:
                lines.append("That move is what is pulling the portfolio down right now.")
            quote = _first_snippet(brief.get("sources"))
            if quote:
                lines.append(quote)
            lines.append("No buy or sell advice — I can dig into price or sources if you want.")
            return " ".join(lines)

        verdict = sit.get("expected_verdict") or "a risk check"
        addr = sit.get("address") or sit.get("url") or ""
        lines = [
            f"Pine here — demo scenario {brief.get('title') or asset}. "
            f"I'm treating this as {verdict}."
        ]
        if addr:
            lines.append(f"Subject: {addr}.")
        quote = _first_snippet(brief.get("sources"))
        if quote:
            lines.append(quote)
        ask = (brief.get("ask_pine") or "").strip()
        if ask and "get_price" not in ask and "gather_crash" not in ask:
            lines.append(ask)
        lines.append("No buy or sell advice.")
        return " ".join(lines)

    if incident and incident.get("incident_id"):
        asset = incident.get("asset") or "the asset"
        note = incident.get("note") or ""
        lines = [
            f"Pine here — monitor alert. {asset} {incident.get('event', 'move').lower()} "
            f"to about {_fmt_price(incident.get('price'))}, {_fmt_pct(incident.get('change_24h_pct'))} "
            f"on the day."
        ]
        reasons = incident.get("reasons") or []
        if reasons:
            lines.append(str(reasons[0]))
        if note:
            lines.append(note if note.endswith(".") else note + ".")
        lines.append("No buy or sell advice — want me to pull live context?")
        return " ".join(lines)

    return (
        "Hi, I'm Pine. I can check tokens, links, and price moves, or look at your screen "
        "if you share it."
    )


def incident_prompt(incident: dict[str, Any]) -> str:
    speech = opening_speech(None, incident)
    return (
        "Speak first RIGHT NOW. Do not greet generically. Do not ask what they are worried about. "
        "Do not call any tools in this turn. Say EXACTLY this report, then stop:\n"
        f"{speech}"
    )


def demo_brief_prompt(brief: dict[str, Any]) -> str:
    speech = opening_speech(brief, None)
    return (
        "Speak first RIGHT NOW. Do not greet generically. Do not ask what they are worried about. "
        "Do not call any tools in this turn. Ignore any ask_pine that tells you to call tools first. "
        "Say EXACTLY this report, then stop:\n"
        f"{speech}"
    )


def opening_instructions(
    brief: dict[str, Any] | None, incident: dict[str, Any] | None
) -> str:
    if brief:
        return demo_brief_prompt(brief)
    if incident and incident.get("incident_id"):
        return incident_prompt(incident)
    return (
        "Say EXACTLY this, then stop: "
        "Hi, I'm Pine. I can check tokens, links, and price moves, or look at your screen "
        "if you share it."
    )
