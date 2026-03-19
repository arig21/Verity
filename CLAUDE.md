# CLAUDE.md — Verity Project Context

Read this file at the start of every session. It contains everything you
need to understand the codebase and continue development correctly.

---

## What Verity Is

Verity is a multi-chain crypto whale intelligence platform. It tracks large
cryptocurrency transactions (above a configurable USD threshold) across
blockchain networks in real time, stores them in a local database, and
surfaces them via a console monitor, a Streamlit dashboard, and Telegram
alerts.

**Primary user:** A freshman CS/FinTech student — explanations in code
comments should be educational, not assumed knowledge.

---

## Tech Stack and Rationale

| Tool | Why |
|---|---|
| Python | Primary language; good ecosystem for blockchain + data work |
| `requests` | HTTP calls to Etherscan and CoinGecko APIs |
| `python-dotenv` | Loads `.env` file into `os.environ`; zero-change deploy to production |
| `SQLAlchemy` | ORM for SQLite; can swap to PostgreSQL by changing one connection string |
| `SQLite` | Zero-install file database; perfect for a personal analytics tool |
| `pandas` | Reads `whales.csv`; will power dashboard data transforms |
| `web3` | Reserved for future direct RPC node connections |
| `streamlit` | Dashboard (not yet built) — Python-native, no JS needed |
| `plotly` | Charts for the dashboard |
| `python-telegram-bot` | Alert delivery (not yet built) |
| `pytest` | Tests in `tests/` |

---

## The Abstract Connector Pattern

**File:** `src/connectors/base.py`

`ChainConnector` is an abstract base class (ABC) that defines a contract:
every blockchain connector must implement these three methods:

- `get_recent_transactions(wallet_address, limit)` → list of standard dicts
- `get_wallet_label(wallet_address)` → human label or shortened address
- `get_usd_value(amount, token_symbol)` → USD float

**Why this matters:** `src/monitor.py` only calls these three methods. It
holds a `ChainConnector` reference, not an `EthereumConnector`. To add
Solana, write `SolanaConnector(ChainConnector)` in `src/connectors/solana.py`
and pass it to `run_poll()`. Zero changes to the monitor, database, or
dashboard.

**Standard transaction schema** (every connector must return dicts in this
exact shape):

```python
{
    "chain":          str,       # "ethereum" | "solana"
    "wallet_address": str,
    "wallet_label":   str,
    "tx_hash":        str,
    "token_symbol":   str,
    "amount_native":  float,
    "amount_usd":     float,
    "direction":      str,       # "in" | "out"
    "timestamp":      datetime,  # timezone-aware UTC
    "explorer_url":   str,
}
```

---

## Coding Standards

These must be followed in ALL new code:

1. **Type hints on every function** — parameters and return type.
   ```python
   def save_transaction(tx: dict) -> bool:
   ```

2. **Docstrings on every function** — at minimum one sentence explaining
   what it does. Use Args/Returns sections for non-trivial functions.

3. **No hardcoded values** — all config comes from `src/config.py`.
   Never write `threshold = 100000` in a module; use `config.WHALE_THRESHOLD_USD`.

4. **Errors logged, not raised** — external API failures should log an error
   and return a safe fallback (empty list, 0.0, False) rather than letting
   an exception propagate and crash the monitor loop.
   ```python
   except Exception as exc:
       logger.error("Etherscan fetch failed: %s", exc)
       return []
   ```

5. **No secrets in code** — API keys live only in `.env`. The `.env` file
   must never be committed to git.

---

## Project Structure

```
verity/
  src/
    connectors/
      __init__.py
      base.py          # ChainConnector ABC — DO NOT change the schema here
      ethereum.py      # EthereumConnector implementation
    __init__.py
    monitor.py         # Main entry point and poll loop
    database.py        # All SQLAlchemy models and DB functions
    config.py          # Loads and exposes all env vars
  data/
    whales.csv         # User-managed whale address list (address, label cols)
    verity.db          # SQLite database — auto-created on first run
  dashboard/
    app.py             # Streamlit dashboard (TODO)
  alerts/
    telegram_bot.py    # Telegram alerts (TODO)
  tests/
    test_ethereum.py   # pytest tests for EthereumConnector
  .env                 # YOUR REAL KEYS — never commit this
  .env.example         # Template showing required keys — safe to commit
  requirements.txt
```

---

## Current Status

### Phase 1 — Data Pipeline ✅ COMPLETE (March 18, 2026)

First live test confirmed end-to-end pipeline is working against real Ethereum mainnet data:

- **21 transactions** found in first poll
- **$184M total volume** tracked across those transactions
- All data persisted correctly to `verity.db`

Everything below was built and is confirmed working:

- `src/config.py` — env var loader with clear error messages
- `src/connectors/base.py` — abstract `ChainConnector` with standard schema
- `src/connectors/ethereum.py` — Etherscan + CoinGecko implementation with:
  - Normal ETH transfers + ERC-20 token transfers
  - 5-minute price cache to avoid CoinGecko rate limits
  - Built-in labels for 5 known whale addresses (Binance, Coinbase, Kraken)
  - Graceful API error handling (returns [] not exception)
- `src/database.py` — SQLAlchemy Transaction model, init/save/query/stats
- `src/monitor.py` — poll loop, CSV loading, console output, `--test` flag
- `tests/test_ethereum.py` — pytest tests for label logic
- `data/whales.csv` — populated with 10 tracked DeFi whale wallets (see schema note below)

### Phase 2 — Telegram Alert System ⏳ IN PROGRESS

- `alerts/telegram_bot.py` — Telegram alert integration (next build target)

### Not Yet Started ❌
- `dashboard/app.py` — Streamlit dashboard with charts
- Multi-chain support (Solana connector)

### Phase 2 Build Plan — Telegram Alerts

The `alerts/telegram_bot.py` module should:

1. Import `python-telegram-bot` (already in `requirements.txt`)
2. Read `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` from `config.py`
3. Expose a single function: `send_alert(tx: dict) -> None`
4. Format message using the standard transaction schema:
   ```
   🐋 WHALE ALERT
   {wallet_label} | {direction.upper()} | {amount_native:,.0f} {token_symbol}
   💵 ${amount_usd:,.0f}
   🔗 {explorer_url}
   ```
5. Call `send_alert(tx)` inside `monitor.py`'s poll loop, after `save_transaction(tx)`, only when `tx["amount_usd"] >= config.WHALE_THRESHOLD_USD`
6. Wrap in try/except — a failed Telegram call must never crash the poll loop

**Rate limit reminder:** Telegram allows max 20 messages/min to the same chat.
If a poll surfaces many transactions, batch or queue alerts. See `docs/technical_constraints.md`.

---

## whales.csv Schema

The `data/whales.csv` file has been expanded from the original 2-column format. Current schema (8 columns):

```
address, label, category, estimated_30d_volume_usd, known_identity,
recent_activity_note, data_source, etherscan_link
```

`src/monitor.py` currently reads only `address` and `label` — the extra columns are
informational and safe to ignore. If you add CSV parsing logic, use `address` and `label`
as the primary keys; treat all other columns as optional metadata.

---

## API Notes

- **Etherscan** free tier: 5 req/sec, 100k req/day. Get key at etherscan.io/register.
  Standard plan ($49/mo): 10 req/sec, 200k req/day — recommended for production polling.
- **CoinGecko** public API: ~5–30 req/min (dynamic). No key needed. Prices cached 5 min in connector.
  Analyst plan ($129/mo): 500 req/min — needed if polling many tokens frequently.
- **Telegram Bot**: Create via @BotFather. Get chat ID from @userinfobot.
  Hard limit: 20 messages/min to same chat. Build a queue if alert volume is high.
- Full constraint details: `docs/technical_constraints.md`
