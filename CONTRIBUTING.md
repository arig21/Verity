# Contributing to Verity

Thanks for your interest in contributing. Verity is a Python project for real-time
Ethereum whale tracking. Contributions of all sizes are welcome — bug fixes, new chain
connectors, dashboard improvements, documentation, and tests.

---

## Before You Start

1. **Read `CLAUDE.md` in the project root.** It contains the architecture decisions, coding
   standards, and current build status. Every contribution must follow the standards there.
2. **Check open issues first.** Someone may already be working on what you have in mind.
3. **Open an issue before large PRs.** If you're planning a new connector, major refactor,
   or new feature, open an issue to discuss the approach before writing code. This saves
   everyone time.

---

## Quick Start for Contributors

```bash
# 1. Fork the repo on GitHub, then clone your fork
git clone https://github.com/YOUR-USERNAME/verity.git
cd verity

# 2. Create a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Copy the environment template and add your API keys
cp .env.example .env
# Edit .env with your Etherscan and (optionally) Telegram keys

# 5. Verify everything works
python -m src.monitor --test
pytest tests/
```

---

## How to Contribute

### Reporting Bugs

Open a GitHub Issue with:
- What you expected to happen
- What actually happened (paste the full error / log output)
- Your Python version and OS
- Which API keys you have configured (never paste the keys themselves)

### Suggesting Features

Open a GitHub Issue tagged `enhancement`. Describe the use case first —
"I want to do X" — before proposing a specific implementation.

### Submitting a Pull Request

1. Create a branch from `main`:
   ```bash
   git checkout -b feat/your-feature-name
   ```
2. Make your changes following the coding standards below.
3. Run the test suite — it must pass before you open a PR:
   ```bash
   pytest tests/
   ```
4. Push your branch and open a PR against `main`.
5. Fill in the PR description: what changed, why, and how to test it.

---

## Coding Standards

These are non-negotiable. PRs that don't follow them will be asked to revise.

### 1. Type hints on every function

```python
# ✅ correct
def save_transaction(tx: dict) -> bool:

# ❌ wrong
def save_transaction(tx):
```

### 2. Docstrings on every function

At minimum one sentence. Use `Args` / `Returns` sections for anything non-trivial:

```python
def get_usd_value(amount: float, token_symbol: str) -> float:
    """Convert a token amount to USD using the CoinGecko price cache.

    Args:
        amount: Token quantity in native units.
        token_symbol: Ticker string, e.g. "ETH" or "USDC".

    Returns:
        USD value as a float, or 0.0 if the price lookup fails.
    """
```

### 3. No hardcoded values — use `config.py`

```python
# ✅ correct
if tx["amount_usd"] >= config.WHALE_THRESHOLD_USD:

# ❌ wrong
if tx["amount_usd"] >= 100000:
```

### 4. Errors logged, not raised

External API failures must log and return a safe fallback — never crash the monitor loop:

```python
# ✅ correct
except Exception as exc:
    logger.error("Etherscan fetch failed: %s", exc)
    return []

# ❌ wrong — lets an API timeout kill the whole program
except Exception:
    raise
```

### 5. No secrets in code

API keys live only in `.env`. The `.env` file is in `.gitignore` — keep it that way.
Never commit real keys, even in tests.

---

## Adding a New Chain Connector

This is the most impactful type of contribution (Solana, Base, etc.).

The architecture is designed specifically to make this easy. Here's exactly what to do:

### Step 1 — Create `src/connectors/{chain}.py`

Subclass `ChainConnector` from `src/connectors/base.py` and implement the three required methods:

```python
from src.connectors.base import ChainConnector

class SolanaConnector(ChainConnector):

    def get_recent_transactions(self, wallet_address: str, limit: int = 10) -> list[dict]:
        """Fetch recent transactions for a Solana wallet via Helius or Solscan."""
        ...

    def get_wallet_label(self, wallet_address: str) -> str:
        """Return a human-readable label for a known wallet, or a shortened address."""
        ...

    def get_usd_value(self, amount: float, token_symbol: str) -> float:
        """Convert a SOL or SPL token amount to USD."""
        ...
```

### Step 2 — Return the standard transaction schema

Every connector must return dicts in this exact shape (defined in `base.py`):

```python
{
    "chain":          str,       # e.g. "solana"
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

### Step 3 — Add tests in `tests/test_{chain}.py`

Mirror the structure of `tests/test_ethereum.py`. At minimum test:
- Label logic (known addresses return correct labels)
- That the method returns an empty list on API failure (not an exception)
- That returned dicts contain all required schema keys

### Step 4 — Document any new `.env` variables in `.env.example`

```bash
# Solana (optional — only needed if using SolanaConnector)
HELIUS_API_KEY=your_helius_key_here
```

### Step 5 — Open a PR

That's it. `src/monitor.py` and `src/database.py` require zero changes —
the connector pattern handles everything.

---

## Adding to `data/whales.csv`

If you want to contribute new high-value wallet addresses to the default watch list,
add rows to `data/whales.csv`. The schema is:

```
address, label, category, estimated_30d_volume_usd, known_identity,
recent_activity_note, data_source, etherscan_link
```

Only `address` and `label` are required. Please include a `data_source` so the
provenance is auditable. Do not add addresses without a public, verifiable source.

---

## Running Tests

```bash
# Run all tests
pytest tests/

# Run with verbose output
pytest tests/ -v

# Run a specific test file
pytest tests/test_ethereum.py
```

Tests use mocked API responses — no real API keys are needed to run the test suite.

---

## Project Roadmap

See the roadmap table in `README.md` for what's planned. If you want to pick up a
phase, comment on the relevant issue or open a new one to claim it.

| Phase | Status | Good first contribution? |
|-------|--------|--------------------------|
| Phase 2 — Telegram Alerts | ⏳ In Progress | Yes — `alerts/telegram_bot.py` |
| Phase 3 — Dashboard | 🔲 Planned | Yes — `dashboard/app.py` (Streamlit) |
| Phase 4 — Solana Connector | 🔲 Planned | Yes — follow the connector guide above |

---

## Code of Conduct

Be respectful. Critique code, not people. If something is unclear, ask — don't assume.
This project is built to be educational as well as functional, so questions from newer
developers are especially welcome.

---

*Questions? Open a GitHub Issue or discussion.*
