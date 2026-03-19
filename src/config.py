"""
config.py — Central configuration loader for Verity.

All settings come from a .env file (or real environment variables).
This is the ONLY place in the codebase that reads env vars. Every other
module imports from here. That way, if a key name changes, you fix it in
one place — not scattered across ten files.

Why python-dotenv?
  It reads a local .env file and injects the values into os.environ so
  the rest of the code can use os.getenv() as normal. In production you'd
  skip the .env file and set real environment variables instead — zero
  code changes needed.
"""

import os
import logging
from pathlib import Path
from dotenv import load_dotenv

# Load .env from the project root (two levels up from this file).
# If the file doesn't exist, load_dotenv() silently does nothing — real
# environment variables (if set) will still work.
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_env_path)

logger = logging.getLogger(__name__)


def _require(key: str) -> str:
    """Return the value of a required environment variable, or raise a clear error."""
    value = os.getenv(key)
    if not value:
        raise EnvironmentError(
            f"Required environment variable '{key}' is not set. "
            f"Copy .env.example to .env and fill in your values."
        )
    return value


def _optional(key: str, default: str) -> str:
    """Return the value of an optional environment variable, falling back to default."""
    return os.getenv(key, default)


# ── Required keys ─────────────────────────────────────────────────────────────
# These will raise a clear error at startup if missing, rather than failing
# mysteriously later when the API is actually called.
ETHERSCAN_API_KEY: str = _require("ETHERSCAN_API_KEY")

# ── Optional keys (needed only for Telegram alerts) ───────────────────────────
TELEGRAM_BOT_TOKEN: str = _optional("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID: str = _optional("TELEGRAM_CHAT_ID", "")

# ── Tunable parameters ────────────────────────────────────────────────────────
# Minimum USD value of a transaction before Verity considers it a "whale move".
WHALE_THRESHOLD_USD: float = float(_optional("WHALE_THRESHOLD_USD", "100000"))

# Seconds between each full poll of all tracked wallets.
POLL_INTERVAL_SECONDS: int = int(_optional("POLL_INTERVAL_SECONDS", "60"))
