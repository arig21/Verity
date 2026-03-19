# Verity — Crypto Whale Intelligence Platform

> **Phase 1 complete.** Data pipeline is live — 21 transactions found, $184M volume tracked in first test run. **Phase 2 (Telegram alerts) in progress.**

Verity tracks large cryptocurrency transactions ("whale moves") across blockchain networks in real time. It polls 20 pre-loaded whale wallet addresses via the Etherscan API, filters for transactions above a USD threshold you control, stores everything in a local SQLite database, and delivers alerts to your terminal and Telegram. A Streamlit dashboard (Phase 3) will surface historical charts, per-wallet drill-downs, and a live alert feed. The architecture is built to add Solana (and other chains) with zero changes to the monitoring, database, or dashboard layers.

---

## Quick Start

### 1. Clone and install

```bash
git clone <your-repo-url>
cd verity
pip install -r requirements.txt
```

### 2. Set up your API keys

```bash
cp .env.example .env
```

Open `.env` in any text editor and fill in your values (see **API Keys** section below).

### 3. Add whale addresses

`data/whales.csv` comes pre-populated with 20 tracked wallets — MEV bots, market makers,
institutional OTC desks, and individual whales active in the last 7 days. Add your own:

```
address,label,category,estimated_30d_volume_usd,known_identity,recent_activity_note,data_source,etherscan_link
0x28C6c06298d514Db089934071355E5743bf21d60,My Whale Label,,,,,,
```

Only the `address` and `label` columns are required — all others are optional metadata.
If the file is empty, Verity falls back to 3 built-in Binance/Coinbase wallets for testing.

### 4. Run a test

```bash
python -m src.monitor --test
```

This runs a single poll and exits. The first live test returned **21 transactions** totalling **$184M in volume**. You'll see output like:

```
──────────────────────────────────────────────────────────────────────
  VERITY — Whale Intelligence Monitor
  Tracking 20 wallets  |  Threshold: $100,000
  Mode: single poll (--test)
──────────────────────────────────────────────────────────────────────

[VERITY] 14:23:01 | jaredfromsubway.eth             | OUT | 1,200 ETH   |    $4,056,000 | 0xae2F...aE13 | etherscan.io/tx/0xabc...
[VERITY] 14:23:02 | Cumberland DRW                  | IN  |    14,800 ETH |  $30,784,000 | 0xCFFa...0703 | etherscan.io/tx/0xdef...
...
────────────────────────────────────────────────────────────────
  21 transactions found  |  $184,000,000 total volume
────────────────────────────────────────────────────────────────
```

### 5. Run continuously

```bash
python -m src.monitor
```

Polls every `POLL_INTERVAL_SECONDS` seconds (default: 60). Press `Ctrl+C` to stop.

---

## API Keys

| Key | Where to get it | Cost |
|---|---|---|
| `ETHERSCAN_API_KEY` | [etherscan.io/register](https://etherscan.io/register) → API Keys → Add | Free |
| `TELEGRAM_BOT_TOKEN` | Message `@BotFather` on Telegram, send `/newbot` | Free |
| `TELEGRAM_CHAT_ID` | Message `@userinfobot` on Telegram — it replies with your ID | Free |
| CoinGecko | No key needed — the public price API requires no registration | Free |

---

## Roadmap

| Phase | Status | Description |
|-------|--------|-------------|
| **Phase 1 — Data Pipeline** | ✅ Complete | Etherscan polling, CoinGecko pricing, SQLite storage, console monitor |
| **Phase 2 — Telegram Alerts** | ⏳ In Progress | Real-time alerts via `alerts/telegram_bot.py` |
| **Phase 3 — Dashboard** | 🔲 Planned | Streamlit dark-theme dashboard: KPI row, live alert feed, per-wallet drill-down, volume heatmap |
| **Phase 4 — Multi-chain** | 🔲 Planned | Solana connector via Helius / Solscan |

---

## Project Structure

```
verity/
├── src/
│   ├── connectors/
│   │   ├── base.py          # Abstract ChainConnector — the "contract" all chains implement
│   │   └── ethereum.py      # Ethereum implementation (Etherscan + CoinGecko)
│   ├── config.py            # Loads all settings from .env — single source of truth
│   ├── database.py          # SQLAlchemy models + init/save/query functions
│   └── monitor.py           # Main entry point and polling loop
├── data/
│   ├── whales.csv           # 20 tracked whale addresses (8-column schema)
│   └── verity.db            # Auto-created SQLite database (after first run)
├── docs/
│   ├── competitor_analysis.docx   # Nansen / Arkham / Whalemap analysis
│   ├── technical_constraints.md  # API rate limits (Etherscan, CoinGecko, Telegram)
│   ├── dashboard_inspiration.md  # Streamlit UI/UX improvements for Phase 3
│   └── github_profile.md         # Repo description and topics for GitHub
├── dashboard/
│   └── app.py               # Streamlit dashboard — dark theme, KPI row, live feed (Phase 3)
├── alerts/
│   └── telegram_bot.py      # Telegram alert bot (Phase 2 — in progress)
├── tests/
│   └── test_ethereum.py     # pytest tests
├── .env.example             # Template — copy to .env and fill in keys
└── requirements.txt
```

---

## Configuration

All settings live in `.env`:

| Variable | Default | Description |
|---|---|---|
| `ETHERSCAN_API_KEY` | — | **Required.** Your Etherscan API key. |
| `TELEGRAM_BOT_TOKEN` | — | Optional. Needed for alert notifications. |
| `TELEGRAM_CHAT_ID` | — | Optional. Your Telegram user ID. |
| `WHALE_THRESHOLD_USD` | `100000` | Minimum USD value to track ($100k). |
| `POLL_INTERVAL_SECONDS` | `60` | Seconds between polls. |

---

## Running Tests

```bash
pytest tests/
```

---

## Dashboard (Phase 3)

The Streamlit dashboard (`dashboard/app.py`) is planned for Phase 3. Run it with:

```bash
streamlit run dashboard/app.py
```

The dashboard will display:

- **KPI summary row** — transactions (24h), volume (24h), active wallets, largest single transaction, top token
- **Live alert feed** — auto-refreshing sidebar panel showing the most recent whale moves as they happen (30-second refresh via `st.fragment`)
- **Volume over time** — Plotly line chart of tracked transaction volume by hour
- **Whale activity heatmap** — average volume by hour-of-day × day-of-week, revealing when tracked wallets typically move
- **Per-wallet drill-down** — select any wallet from `whales.csv` to see its full transaction history, IN vs OUT breakdown, and all-time stats
- **Dark theme** — custom colour palette matching Verity's brand (configured in `.streamlit/config.toml`)

See `docs/dashboard_inspiration.md` for the full UI/UX specification and the five specific improvements prioritised for after V1 ships.

---

## Screenshots

> 📸 **Screenshots will be added here once the Phase 3 dashboard is built.**

<!-- PLACEHOLDER — replace the block below with actual screenshots after dashboard/app.py is complete -->

```
┌──────────────────────────────────────────────────────────────────────────┐
│  VERITY  |  Whale Intelligence Dashboard                    [dark theme] │
├──────────┬──────────┬────────────┬──────────────────┬───────────────────┤
│ 47 txns  │  $284M   │  14/20     │  $44M            │  ETH              │
│ (24h)    │  volume  │  wallets   │  largest tx      │  top token        │
├──────────┴──────────┴────────────┴──────────────────┴───────────────────┤
│  [Volume over time chart]                    │  🐋  14:23 Cumberland... │
│                                              │  🔴  14:19 jaredfrom...  │
│  [Whale heatmap — hour × day of week]        │  🐋  13:55 Polychain...  │
└──────────────────────────────────────────────┴───────────────────────────┘
```

---

## Architecture Note

Verity uses an abstract `ChainConnector` base class so adding Solana (or any other chain) requires only one new file — `src/connectors/solana.py` — with zero changes to the monitor, database, or dashboard. See `CLAUDE.md` for full technical details.

---

## Reference

- `CLAUDE.md` — full codebase context, coding standards, and Phase 2 build plan (read this before every dev session)
- `docs/technical_constraints.md` — hard API rate limits for Etherscan, CoinGecko, and Telegram
- `docs/dashboard_inspiration.md` — Streamlit UI/UX improvements and reference projects for Phase 3
- `docs/competitor_analysis.docx` — competitive landscape and market positioning
- `docs/github_profile.md` — repo description and topics for GitHub
