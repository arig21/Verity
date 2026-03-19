"""
monitor.py -- Main monitoring loop for Verity.

This is the entry point of the application. Run it with:
  python -m src.monitor           # continuous mode (polls every N seconds)
  python -m src.monitor --test    # single-poll mode, then exits
"""

import argparse
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.connectors.ethereum import EthereumConnector, KNOWN_LABELS
from src.database import init_db, save_transaction, get_stats

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("verity.monitor")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
WHALES_CSV = DATA_DIR / "whales.csv"
DB_PATH = DATA_DIR / "verity.db"

BUILTIN_TEST_WHALES: list[tuple[str, str]] = list(KNOWN_LABELS.items())[:3]


def load_whales() -> list[tuple[str, str]]:
    """Load whale addresses from data/whales.csv, falling back to built-in list."""
    if WHALES_CSV.exists():
        try:
            df = pd.read_csv(WHALES_CSV)
            df = df.dropna(subset=["address"])
            df["address"] = df["address"].str.strip()
            df["label"] = df["label"].fillna("").str.strip()
            rows = [(row["address"], row["label"] or row["address"]) for _, row in df.iterrows()]
            if rows:
                logger.info("Loaded %d whale addresses from %s", len(rows), WHALES_CSV)
                return rows
        except Exception as exc:
            logger.warning("Could not read %s: %s -- using built-in test whales", WHALES_CSV, exc)
    logger.info("Using %d built-in test whale addresses", len(BUILTIN_TEST_WHALES))
    return BUILTIN_TEST_WHALES


def format_transaction(tx: dict) -> str:
    """Format a transaction dict into a human-readable console line."""
    ts: datetime = tx["timestamp"]
    local_ts = ts.astimezone()
    time_str = local_ts.strftime("%H:%M:%S")
    direction = tx["direction"].upper()
    label = tx["wallet_label"]
    symbol = tx["token_symbol"]
    amount_native = tx["amount_native"]
    amount_usd = tx["amount_usd"]
    tx_hash = tx["tx_hash"]
    short_hash = f"0x{tx_hash[2:6]}...{tx_hash[-4:]}" if len(tx_hash) > 10 else tx_hash
    explorer = tx["explorer_url"].replace("https://", "")
    if amount_native >= 1:
        native_str = f"{amount_native:,.4f}".rstrip("0").rstrip(".")
    else:
        native_str = f"{amount_native:.6f}".rstrip("0")
    usd_str = f"${amount_usd:,.0f}"
    return (
        f"[VERITY] {time_str} | {label:<30} | {direction:>3} | "
        f"{native_str} {symbol:<6} | {usd_str:>14} | {short_hash} | {explorer}"
    )


def run_poll(
    connector: EthereumConnector,
    whales: list[tuple[str, str]],
    threshold_usd: float,
) -> int:
    """Run one full poll cycle across all tracked whale wallets. Returns count of new txns."""
    new_count = 0

    # Pre-warm price cache for ALL known tokens in ONE batch call before
    # the wallet loop starts. This way every _get_price call during parsing
    # is a cache hit, and we use at most 3 CoinGecko API calls per poll cycle
    # (one per 25-token chunk) regardless of how many wallets we track.
    from src.connectors.ethereum import COINGECKO_IDS
    connector.prefetch_prices(list(COINGECKO_IDS.keys()))

    for address, label in whales:
        logger.debug("Polling wallet: %s (%s)", label, address)
        txns = connector.get_recent_transactions(address, limit=20)
        for tx in txns:
            if tx["amount_usd"] < threshold_usd:
                continue
            was_new = save_transaction(tx)
            if was_new:
                new_count += 1
                print(format_transaction(tx))
    return new_count


def main() -> None:
    """Main entry point: parses args, initialises components, runs poll or loop."""
    parser = argparse.ArgumentParser(description="Verity -- Crypto Whale Intelligence Monitor")
    parser.add_argument(
        "--test",
        action="store_true",
        help="Run a single poll and exit.",
    )
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    init_db(str(DB_PATH))
    connector = EthereumConnector(api_key=config.ETHERSCAN_API_KEY)
    whales = load_whales()
    threshold = config.WHALE_THRESHOLD_USD
    interval = config.POLL_INTERVAL_SECONDS

    sep = "-" * 70
    print(f"\n{sep}")
    print("  VERITY -- Whale Intelligence Monitor")
    print(f"  Tracking {len(whales)} wallets  |  Threshold: ${threshold:,.0f}")
    mode_str = "single poll (--test)" if args.test else f"continuous ({interval}s interval)"
    print(f"  Mode: {mode_str}")
    print(f"{sep}\n")

    if args.test:
        print("Running single test poll...\n")
        new = run_poll(connector, whales, threshold)
        stats = get_stats()
        print(f"\n{sep}")
        print(f"  Poll complete. New transactions found: {new}")
        print(f"  DB total: {stats['total_count']} txns | Volume: ${stats['total_volume_usd']:,.0f}")
        if stats["most_active_wallet_24h"]:
            print(f"  Most active (24h): {stats['most_active_label_24h']}")
        print(f"{sep}\n")
        if new == 0:
            print(
                "No transactions above the threshold were found.\n"
                "This is expected with a placeholder API key.\n\n"
                "To see real whale transactions:\n"
                "  1. Get a free Etherscan API key at https://etherscan.io/register\n"
                "  2. Open verity/.env and replace 'YourApiKeyToken' with your real key\n"
                "  3. Run: python -m src.monitor --test"
            )
        return

    logger.info("Starting continuous monitoring. Press Ctrl+C to stop.")
    try:
        while True:
            run_poll(connector, whales, threshold)
            logger.info("Poll complete. Sleeping %ds...", interval)
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n\nMonitor stopped by user.")


if __name__ == "__main__":
    main()
