"""Monitor loop: poll prices, apply the rules, open an incident, notify listeners.

Run standalone (no crash button):  python -m monitor.loop
Normally it runs inside monitor.app, which adds the crash button endpoints.
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Any, Awaitable, Callable

from mcp_server import config  # noqa: F401  (loads .env)
from monitor import incident, pine_client
from monitor.rules import NONE, classify_event

log = logging.getLogger("pine.monitor")

IncidentHandler = Callable[[dict[str, Any]], Awaitable[None] | None]


def _langfuse():
    """Langfuse client if keys are configured, else None (the monitor works without it)."""
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        return None
    host = os.getenv("LANGFUSE_HOST", "").split("#", 1)[0].strip()
    if host:
        os.environ.setdefault("LANGFUSE_BASE_URL", host)
    try:
        from langfuse import get_client

        return get_client()
    except Exception as exc:  # noqa: BLE001 - tracing must never stop the monitor
        log.warning("Langfuse disabled: %s", exc)
        return None


class Monitor:
    def __init__(
        self,
        assets: list[str] | None = None,
        interval_s: float | None = None,
        fetch: Callable[[list[str]], Awaitable[list[dict[str, Any]]]] = pine_client.get_prices,
    ):
        env_assets = os.getenv("WATCHED_ASSETS", "USDC,ETH")
        self.assets = assets or [a.strip().upper() for a in env_assets.split(",") if a.strip()]
        # Slow by default to respect CoinGecko's free rate limit; the crash button wakes the loop instantly.
        self.interval_s = interval_s if interval_s is not None else float(os.getenv("MONITOR_INTERVAL_S", "15"))
        self.fetch = fetch
        self.handlers: list[IncidentHandler] = []
        self.last_readings: dict[str, dict[str, Any]] = {}
        self.last_error: str | None = None
        self._wake = asyncio.Event()
        self._lf = _langfuse()

    def on_incident(self, handler: IncidentHandler) -> None:
        """Register a callback for new incidents (task 17: make Pine speak first)."""
        self.handlers.append(handler)

    def wake(self) -> None:
        """Check now instead of waiting for the next interval."""
        self._wake.set()

    async def check_once(self) -> dict[str, Any] | None:
        """One poll: fetch prices, classify, open an incident if needed. Returns the new incident or None."""
        try:
            readings = await self.fetch(self.assets)
            self.last_error = None
        except Exception as exc:  # noqa: BLE001 - server down etc.; keep looping
            self.last_error = f"{exc.__class__.__name__}: {exc}"
            log.warning("price fetch failed: %s", self.last_error)
            return None

        if incident.get():  # one incident at a time until /reset
            for r in readings:
                self.last_readings[str(r.get("asset", "?")).upper()] = r
            return None

        for reading in readings:
            self.last_readings[str(reading.get("asset", "?")).upper()] = reading
            event = classify_event(reading)
            if event["event"] == NONE:
                continue
            new = incident.create(event, reading)
            self._trace(new, reading, event)
            log.warning("INCIDENT %s: %s", new["incident_id"], "; ".join(event["reasons"]))
            await self._notify(new)
            return new
        return None

    async def run(self) -> None:
        log.info("monitor watching %s every %.0fs", ", ".join(self.assets), self.interval_s)
        while True:
            await self.check_once()
            self._wake.clear()
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=self.interval_s)
            except asyncio.TimeoutError:
                pass

    async def _notify(self, new: dict[str, Any]) -> None:
        for handler in self.handlers:
            try:
                result = handler(new)
                if asyncio.iscoroutine(result):
                    await result
            except Exception:  # noqa: BLE001 - one bad listener must not stop the monitor
                log.exception("incident handler failed")

    def _trace(self, new: dict[str, Any], reading: dict[str, Any], event: dict[str, Any]) -> None:
        lf = self._lf
        if lf is None:
            return
        try:
            from langfuse import propagate_attributes

            with lf.start_as_current_observation(as_type="span", name="monitor.detect", input=reading) as root:
                with propagate_attributes(
                    session_id=new["incident_id"],
                    tags=["pine", "monitor", config.DEMO_MODE],
                    trace_name="monitor.detect",
                ):
                    with lf.start_as_current_observation(
                        as_type="span", name="rules.classify_event", input=reading
                    ) as rule_span:
                        rule_span.update(output=event)
                    lf.score_current_trace(
                        name="event_class", value=event["event"], data_type="CATEGORICAL",
                        comment="; ".join(event["reasons"]),
                    )
                    root.update(output=new)
            lf.flush()
        except Exception as exc:  # noqa: BLE001
            log.warning("Langfuse trace failed: %s", exc)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    asyncio.run(Monitor().run())


if __name__ == "__main__":
    main()
