"""
base.py — Abstract base class for all blockchain connectors.

WHY THIS ABSTRACTION EXISTS
─────────────────────────────
Right now Verity only tracks Ethereum. In a few weeks you might want to
add Solana, then Base, then Arbitrum. Without an abstraction, you'd copy-
paste the monitoring loop and database code for each chain — a maintenance
nightmare.

The solution: define a contract (ChainConnector) that every chain must
honour. The monitor.py loop only calls methods defined here. Adding Solana
means writing a new SolanaConnector(ChainConnector) class — monitor.py
needs zero changes.

This pattern is called the "Strategy" or "Plugin" pattern and is one of
the most important design patterns in professional software.

STANDARD TRANSACTION SCHEMA
─────────────────────────────
Every connector must return transaction dicts in exactly this shape so
the database layer and dashboard can treat all chains identically:

{
    "chain":          str,       # "ethereum" | "solana" | etc.
    "wallet_address": str,       # raw on-chain address
    "wallet_label":   str,       # human label or "0x1234...5678"
    "tx_hash":        str,       # unique transaction identifier
    "token_symbol":   str,       # "ETH", "USDC", "SOL", etc.
    "amount_native":  float,     # amount in the token's native units
    "amount_usd":     float,     # USD value at time of detection
    "direction":      str,       # "in" (received) | "out" (sent)
    "timestamp":      datetime,  # UTC datetime of the transaction
    "explorer_url":   str,       # clickable link to block explorer
}
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional


class ChainConnector(ABC):
    """
    Abstract base class that all blockchain connectors must implement.

    Subclass this for every chain you want to support. The monitoring
    loop works with ChainConnector objects so it never needs to know
    which chain it's actually talking to.
    """

    @abstractmethod
    def get_recent_transactions(
        self, wallet_address: str, limit: int = 20
    ) -> list[dict]:
        """
        Fetch the most recent transactions for a wallet address.

        Args:
            wallet_address: The on-chain address to query (e.g. "0x...").
            limit: Maximum number of transactions to return.

        Returns:
            A list of transaction dicts following the standard schema
            defined at the top of this file. Returns an empty list if
            the API is unavailable or the address has no transactions.
        """
        ...

    @abstractmethod
    def get_wallet_label(self, wallet_address: str) -> str:
        """
        Return a human-readable label for a wallet, if known.

        First checks an internal dict of known labels (exchange wallets,
        famous funds, etc.). Falls back to a shortened address like
        "0x1234...5678" so the UI always has something readable to show.

        Args:
            wallet_address: The on-chain address to look up.

        Returns:
            A label string, never None or empty.
        """
        ...

    @abstractmethod
    def get_usd_value(self, amount: float, token_symbol: str) -> float:
        """
        Convert a token amount to its current USD value.

        Implementations should cache prices for a few minutes to avoid
        hammering price APIs on every transaction.

        Args:
            amount: The quantity of tokens (in token's native units, e.g. ETH).
            token_symbol: Ticker symbol, e.g. "ETH", "USDC", "SOL".

        Returns:
            USD value as a float. Returns 0.0 if the price cannot be fetched
            (better to store the transaction with $0 than to crash).
        """
        ...

    # ── Shared helper (not abstract — works the same on every chain) ──────────

    def shorten_address(self, address: str) -> str:
        """
        Return a shortened address string like "0x1234...5678".

        Args:
            address: Full hex address string.

        Returns:
            Shortened string with first 6 and last 4 characters.
        """
        if len(address) <= 10:
            return address
        return f"0x{address[2:6]}...{address[-4:]}"
