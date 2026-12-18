# Pine MCP tool contract

Agreed shapes for the Pine agent (Mazed Percept-1) ↔ tools / FastMCP. Change only after the team agrees.

**Conventions (all tools)**
- Every response includes `ok: true | false`.
- Success payloads include `source` when data comes from an API, cache, or demo override.
- Failures: `{ "ok": false, "error": "<reason>", ...ids }`.
- Facts only — never buy / hold / sell advice.
- `risk_verdict` is deterministic rules only (no LLM).

**Owners:** Dhanish = `get_price` (done). Swathi = the five tools below (`check_token_risk`, `check_domain`, `risk_verdict` done). Musthaq wires Mazed to the MCP URL. Rohith = monitor + tunnel + Langfuse.

---

## `get_price` — DONE (Dhanish)

Current or historical market price via CoinGecko. Demo overrides use `source: "demo-simulation"`.

### Input

| Param | Type | Default | Notes |
|---|---|---|---|
| `asset` | string | required | Ticker (`ETH`, `USDC`), name (`bitcoin`), CoinGecko id (`usd-coin`), or `0x` contract (current price only) |
| `vs_currency` | string | `"usd"` | Quote currency (`usd`, `eur`, …) |
| `date` | string \| null | `null` | Historical day `YYYY-MM-DD` (00:00 UTC). Omit for latest. Not supported with contract addresses |
| `chain` | string | `"ethereum"` | CoinGecko platform id; only used with a contract address |

### Success output

```json
{
  "ok": true,
  "asset": "USDC",
  "coingecko_id": "usd-coin",
  "name": "USD Coin",
  "vs_currency": "usd",
  "price": 0.999479,
  "change_24h_pct": -0.0112,
  "market_cap": 69242477751,
  "volume_24h": 1234567890.12,
  "as_of": "2026-04-18T10:15:22+00:00",
  "fetched_at": "2026-04-18T10:15:23.456789+00:00",
  "source": "coingecko-live",
  "stale": false
}
```

| Field | Notes |
|---|---|
| `source` | `"coingecko-live"` \| `"cache"` \| `"demo-simulation"` |
| `stale` | `true` when serving cache after a live failure (also may include `warning`) |
| `warning` | Present only on stale cache fallback (why live failed) |
| `note` | Present on demo overrides (e.g. depeg replay text) |
| `fetched_at` | Set on fresh live fetches (written into cache) |
| Contract lookups | `asset` = address; `coingecko_id` / `name` may be `null`; extra `chain` |

### Error output

```json
{
  "ok": false,
  "asset": "NOPE",
  "error": "No CoinGecko asset found for 'NOPE'"
}
```

### Example — USDC live

```json
{
  "ok": true,
  "asset": "USDC",
  "coingecko_id": "usd-coin",
  "name": "USD Coin",
  "vs_currency": "usd",
  "price": 0.999479,
  "change_24h_pct": -0.0112,
  "market_cap": 69242477751,
  "volume_24h": 8450123456.0,
  "as_of": "2026-04-18T09:41:12+00:00",
  "fetched_at": "2026-04-18T09:41:13.102441+00:00",
  "source": "coingecko-live",
  "stale": false
}
```

---

## PROPOSED — owner: Swathi, confirm before building

Sketches only. Same `ok` / `source` / no-advice conventions. Confirm with Musthaq (Mazed) before locking.

### `get_portfolio`

**In:** `address` (public `0x…`), optional `chain` (default `"ethereum"`).

**Out (sketch):**
```json
{
  "ok": true,
  "address": "0x…",
  "chain": "ethereum",
  "holdings": [
    { "asset": "ETH", "amount": 1.5, "value_usd": 4500.0 },
    { "asset": "USDC", "amount": 3200.0, "value_usd": 3198.3 }
  ],
  "total_value_usd": 7698.3,
  "source": "etherscan+coingecko",
  "as_of": "…"
}
```

Read-only public address only. No keys.

---

### `check_token_risk` — DONE (Swathi)

GoPlus + DexScreener (`token-pairs/v1`) + Etherscan V2, called in parallel. Facts only, no verdict. Answers cached 60 s.

**In:** `address` (token contract `0x…`), optional `chain` (default `"ethereum"`): `ethereum`, `bsc`, `polygon`, `base`, `arbitrum`, `optimism`, `avalanche`, by name or chain id (`"1"`, `"8453"`, …).

**Out:**
```json
{
  "ok": true,
  "address": "0x…",
  "chain": "ethereum",
  "token_name": "Frosty", "token_symbol": "FROST",
  "honeypot": true,
  "cannot_sell_all": false,
  "owner_can_reclaim": false,
  "owner_can_change_balance": false,
  "hidden_owner": false,
  "owner_can_mint": true,
  "transfers_pausable": false,
  "tax_changeable": true,
  "buy_tax_pct": 0,
  "sell_tax_pct": 99,
  "is_proxy": false,
  "goplus_open_source": false,
  "goplus_trust_list": null,
  "holder_count": 42,
  "raw_flags": ["is_honeypot", "is_mintable", "slippage_modifiable"],
  "pairs_found": 2,
  "liquidity_usd": 4200.0,
  "pair_age_days": 3.0,
  "main_dex": "uniswap",
  "contract_verified": false,
  "contract_name": null,
  "sources": ["goplus", "dexscreener", "etherscan"],
  "missing_sources": [],
  "errors": {},
  "source": "goplus+dexscreener+etherscan",
  "fetched_at": "2026-12-18T12:40:00+00:00"
}
```

| Field | Notes |
|---|---|
| Flags | `true` / `false`, or `null` when GoPlus didn't report it |
| `*_tax_pct` | Percent (99 = 99 %) |
| `liquidity_usd`, `pair_age_days` | From the most liquid pool |
| `raw_flags` | Every GoPlus risk flag set to `"1"` |
| `missing_sources` / `errors` | A source that failed is listed here and its fields are left out; the others are still returned |
| All sources failed | `{"ok": false, "error": "all data sources failed", "errors": {…}, "missing_sources": [...]}` |
| Bad input | `{"ok": false, "error": "...", "address": …, "chain": …}` |

---

### `check_domain` — DONE (Swathi)

RDAP (domain age) + GoPlus `phishing_site`, called in parallel, plus local lookalike checks. Facts only, no verdict. Answers cached 60 s.

**In:** `url` (string): a full URL or a bare domain. Handles http/https, paths, ports and punycode (`xn--…`) or Unicode domains.

**Out:**
```json
{
  "ok": true,
  "url": "https://uniswap-airdrop-claim.xyz/claim",
  "domain": "uniswap-airdrop-claim.xyz",
  "unicode_domain": null,
  "registrable_domain": "uniswap-airdrop-claim.xyz",
  "on_phishing_list": false,
  "domain_age_days": 4,
  "registered_at": "2026-12-14T09:00:00+00:00",
  "is_punycode": false,
  "is_official": false,
  "official_brand": null,
  "brand": "uniswap",
  "lookalike_of": "uniswap.org",
  "lookalike_signals": ["brand_name"],
  "sources": ["rdap", "goplus"],
  "missing_sources": [],
  "errors": {},
  "source": "lookalike-rules+rdap+goplus",
  "fetched_at": "2026-12-18T12:55:00+00:00"
}
```

| Field | Notes |
|---|---|
| `domain` | Lowercase ASCII host (punycode form for Unicode domains); `unicode_domain` is set when they differ |
| `lookalike_of` | Official domain being imitated, or `null`. Brands: metamask, uniswap, binance, coinbase, ledger, trezor, opensea, aave (`OFFICIAL_DOMAINS` in `domain.py`) |
| `lookalike_signals` | `brand_name`, `digit_swap` (`un1swap`), `homoglyph` (Cyrillic look-alikes), `punycode` |
| `on_phishing_list` / `domain_age_days` | `null` when that source is missing |
| `missing_sources` / `errors` | `rdap` is missing when there's no record (unregistered domain, or a registry without RDAP) |
| Bad input | `{"ok": false, "url": …, "error": "..."}` (IP addresses aren't supported) |

---

### `explain_event`

**In:** `asset` (e.g. `USDC`), optional `price`, `change_24h_pct`, optional `address` (portfolio for exposure).

**Out (sketch):**
```json
{
  "ok": true,
  "asset": "USDC",
  "event_type": "depeg",
  "move_pct": -12.0,
  "price": 0.88,
  "verified_facts": ["Circle reserves linked to failed bank (historical replay)", "Token contract not compromised"],
  "rumours": [],
  "user_exposure_usd": 3200.0,
  "source": "tools+cache",
  "note": "Replay of March 2023 USDC depeg"
}
```

Gathers facts for the voice script; still no buy/sell language.

---

### `gather_crash_context` — IN PROGRESS (Dhanish)

When an asset or portfolio loss is ≥ `threshold_pct` (default **5%** absolute), scrape **X search + Google News + CoinDesk** via **Olostep** and return snippets for the voice agent.

**In:**
| Field | Required | Notes |
|---|---|---|
| `asset` | yes | e.g. `USDC`, `ETH` |
| `change_24h_pct` | no | from `get_price` |
| `portfolio_loss_pct` | no | portfolio MTM loss % |
| `threshold_pct` | no | default `5` |
| `force` | no | scrape even below threshold (demo) |

**Out:**
```json
{
  "ok": true,
  "asset": "USDC",
  "triggered": true,
  "threshold_pct": 5.0,
  "observed_loss_pct": 12.0,
  "change_24h_pct": -12.0,
  "sources": [
    {"platform": "x", "label": "X search (live)", "url": "https://x.com/search?...", "snippet": "..."},
    {"platform": "news", "label": "Google News", "url": "https://news.google.com/...", "snippet": "..."}
  ],
  "errors": [],
  "source": "olostep-live",
  "note": "Snippets are scraped public pages. Quote them; never invent causes; never say buy/hold/sell."
}
```

Below threshold → `triggered: false`, empty `sources` (no Olostep credits spent). Needs `OLOSTEP_API_KEY` (promo `GRKOLO50K`).

---

### `risk_verdict` — DONE (Swathi)

**In:** `facts` = the whole `check_token_risk` or `check_domain` output, unchanged. Pure function in `mcp_server/tools/rules.py`: no network, no LLM.

**Out:**
```json
{
  "ok": true,
  "verdict": "DANGER",
  "reasons": [
    "HONEYPOT: flagged as a honeypot: you may be able to buy but not sell",
    "HIGH_SELL_TAX: sell tax is 99%",
    "MINTABLE: new tokens can be minted, diluting holders"
  ]
}
```

Each reason is `RULE_NAME: plain text`; DANGER reasons come first. `SAFE` has `reasons: []`.

| `verdict` | Rules (thresholds are constants at the top of `rules.py`) |
|---|---|
| `DANGER` | `HONEYPOT`, `CANNOT_SELL_ALL`, `OWNER_CAN_RECLAIM`, `OWNER_CAN_CHANGE_BALANCE`, `HIDDEN_OWNER`, buy/sell tax ≥ 30 %, liquidity < $10k (or no pair) |
| `CAUTION` | `MINTABLE`, `UNVERIFIED_CONTRACT`, `NEW_PAIR` (< 7 days), liquidity < $50k, tax ≥ 10 %, `DATA_MISSING` (any source failed: never SAFE on an outage), `CENTRALLY_ISSUED` |
| `SAFE` | no rule fired |

**Domain facts** (`check_domain` output): `DANGER` = `PHISHING_SITE`, `BRAND_LOOKALIKE`. `CAUTION` = `NEW_DOMAIN` (< 30 days), `PUNYCODE`, `DATA_MISSING`.

**Centrally issued:** issuer-native USDT/USDC on the 7 chains (by chain + address, see `CENTRALLY_ISSUED` in `rules.py`). Their owner-power flags become one reason, `CENTRALLY_ISSUED: issuer can freeze or change balances` (CAUTION, never DANGER). Honeypot, tax and liquidity rules still apply. Live: USDT → CAUTION, USDC → SAFE.

Deterministic: same inputs → same `verdict` + `reasons`. The model must quote `reasons`, never invent a verdict.
