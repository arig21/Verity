"""
ethereum.py — Ethereum connector using Etherscan + CoinGecko APIs.

Implements ChainConnector for Ethereum mainnet. Two external APIs are used:

  1. Etherscan  — free blockchain explorer API, gives us transaction history.
                  Free tier: 5 calls/second, 100k calls/day.
                  Sign up at https://etherscan.io/register

  2. CoinGecko  — free price oracle API. No API key needed for public endpoints.
                  Rate limit: ~30 calls/minute. We cache prices for 5 minutes
                  to stay well under this limit even when tracking many wallets.
"""

import logging
import time
from datetime import datetime, timezone
from typing import Optional

import requests

from .base import ChainConnector

logger = logging.getLogger(__name__)

# ── Well-known whale labels ────────────────────────────────────────────────────
# Publicly verifiable addresses sourced from Etherscan labels + blockchain
# research. These let you test without needing a whales.csv file.
KNOWN_LABELS: dict[str, str] = {
    # Binance exchange hot/cold wallets
    "0x28C6c06298d514Db089934071355E5743bf21d60": "Binance 14 (Hot Wallet)",
    "0x21a31Ee1afC51d94C2eFcCAa2092aD1028285549": "Binance 15 (Hot Wallet)",
    # Coinbase cold wallet
    "0x71660c4005BA85c37ccec55d0C4493E66Fe775d3": "Coinbase 1 (Cold Wallet)",
    # Kraken exchange wallet
    "0x2910543Af39abA0Cd09dBb2D50200b3E800A63D2": "Kraken 1",
    # Wrapped Bitcoin contract (high-volume ERC-20 minting/burning)
    "0x2260FAC5E5542a773Aa44fBCfeDf7C193bc2C599": "WBTC Contract",
}

# CoinGecko token IDs mapped from ticker symbols.
# Add more as needed when you start tracking additional tokens.
COINGECKO_IDS: dict[str, str] = {
    # Native and wrapped ETH
    "ETH":     "ethereum",
    "WETH":    "weth",
    # Wrapped Bitcoin
    "BTC":     "bitcoin",
    "WBTC":    "wrapped-bitcoin",
    "CBBTC":   "coinbase-wrapped-btc",
    # Stablecoins (also in STABLECOINS set -- short-circuit at $1, no API call)
    "USDT":    "tether",
    "USDC":    "usd-coin",
    "DAI":     "dai",
    "TUSD":    "true-usd",
    "USDP":    "paxos-standard",
    "GUSD":    "gemini-dollar",
    "USDS":    "usds",
    "PYUSD":   "paypal-usd",
    # Liquid staking tokens
    "STETH":   "staked-ether",
    "WSTETH":  "wrapped-steth",
    "CBETH":   "coinbase-wrapped-staked-eth",
    "RETH":    "rocket-pool-eth",
    "METH":    "mantle-staked-ether",
    # DeFi blue-chips
    "LINK":    "chainlink",
    "UNI":     "uniswap",
    "AAVE":    "aave",
    "MKR":     "maker",
    "CRV":     "curve-dao-token",
    "COMP":    "compound-governance-token",
    "SNX":     "havven",
    "YFI":     "yearn-finance",
    "SUSHI":   "sushi",
    "BAL":     "balancer",
    "1INCH":   "1inch",
    "CVX":     "convex-finance",
    "LDO":     "lido-dao",
    "RPL":     "rocket-pool",
    "FXS":     "frax-share",
    "GRT":     "the-graph",
    "DYDX":    "dydx",
    "ENS":     "ethereum-name-service",
    "PENDLE":  "pendle",
    "EIGEN":   "eigenlayer",
    # L2 / cross-chain tokens (ERC-20 representations)
    "MATIC":   "matic-network",
    "POL":     "polygon-ecosystem-token",
    "ARB":     "arbitrum",
    "OP":      "optimism",
    "IMX":     "immutable-x",
    "MNT":     "mantle",
    # Exchange tokens
    "LEO":     "leo-token",
    "OKB":     "okb",
    "CRO":     "crypto-com-chain",
    "BNB":     "binancecoin",
    # Meme coins
    "SHIB":    "shiba-inu",
    "PEPE":    "pepe",
    "FLOKI":   "floki",
    "BRETT":   "brett",
    # Gaming / metaverse
    "SAND":    "the-sandbox",
    "MANA":    "decentraland",
    "AXS":     "axie-infinity",
    "CHZ":     "chiliz",
    "BLUR":    "blur",
    # Other notable ERC-20s
    "BAT":     "basic-attention-token",
    "ZRX":     "0x",
    "NMR":     "numeraire",
    "ANKR":    "ankr",
    "LPT":     "livepeer",
    "OCEAN":   "ocean-protocol",
    "INJ":     "injective-protocol",
    "PAXG":    "pax-gold",
}

# Stablecoins are always $1 — no API call needed.
STABLECOINS: set[str] = {
    "USDC", "USDT", "DAI", "BUSD", "FRAX", "LUSD", "USDP",
    "TUSD", "GUSD", "USDS", "PYUSD", "CRVUSD", "SUSD",
}

# Etherscan V2 API -- V1 (api.etherscan.io/api) was deprecated in 2025.
ETHERSCAN_BASE = "https://api.etherscan.io/v2/api"
COINGECKO_BASE = "https://api.coingecko.com/api/v3"

# Price cache TTL in seconds (5 minutes).
PRICE_CACHE_TTL = 300


class EthereumConnector(ChainConnector):
    """
    Fetches Ethereum transaction data from Etherscan and prices from CoinGecko.

    Args:
        api_key: Your Etherscan API key from etherscan.io/myapikey.
    """

    def __init__(self, api_key: str) -> None:
        """Initialise the connector with an Etherscan API key."""
        self._api_key = api_key
        # Price cache: maps token_symbol -> (usd_price, fetched_at_timestamp)
        self._price_cache: dict[str, tuple[float, float]] = {}
        # Runtime-discovered CoinGecko IDs found via contract address lookup.
        # Each unknown token only costs one extra API call per session.
        self._discovered_ids: dict[str, str] = {}

    # ── Public interface ───────────────────────────────────────────────────────

    def get_recent_transactions(
        self, wallet_address: str, limit: int = 20
    ) -> list[dict]:
        """
        Return up to `limit` recent transactions for the given wallet.

        Fetches both normal ETH transfers and ERC-20 token transfers, merges
        them, sorts by most recent first, and converts each to the standard
        schema so downstream code never needs to know about Etherscan's format.

        Args:
            wallet_address: Ethereum address (checksum or lowercase).
            limit: Maximum number of transactions to return per type.

        Returns:
            List of transaction dicts in the standard Verity schema.
            Returns [] on API failure so the monitor loop keeps running.
        """
        txns: list[dict] = []

        eth_txns = self._fetch_normal_txns(wallet_address, limit)
        erc20_txns = self._fetch_erc20_txns(wallet_address, limit)

        for raw in eth_txns:
            parsed = self._parse_eth_txn(raw, wallet_address)
            if parsed:
                txns.append(parsed)

        for raw in erc20_txns:
            parsed = self._parse_erc20_txn(raw, wallet_address)
            if parsed:
                txns.append(parsed)

        # Sort newest first
        txns.sort(key=lambda t: t["timestamp"], reverse=True)
        return txns[:limit]

    def get_wallet_label(self, wallet_address: str) -> str:
        """
        Return a human-readable label for an Ethereum wallet.

        Checks the built-in KNOWN_LABELS dict (case-insensitive) first.
        Falls back to a shortened address like "0x1234...5678".

        Args:
            wallet_address: Full Ethereum address.

        Returns:
            Label string, never empty.
        """
        # Try exact match first (Etherscan returns checksummed addresses)
        label = KNOWN_LABELS.get(wallet_address)
        if label:
            return label

        # Case-insensitive fallback
        lower = wallet_address.lower()
        for known_addr, known_label in KNOWN_LABELS.items():
            if known_addr.lower() == lower:
                return known_label

        return self.shorten_address(wallet_address)

    def get_usd_value(self, amount: float, token_symbol: str) -> float:
        """
        Convert a token amount to USD using CoinGecko prices.

        Stablecoins (USDC, USDT, DAI, etc.) are returned at face value ($1)
        without making an API call. All other tokens are looked up via
        CoinGecko's /simple/price endpoint with a 5-minute cache.

        Args:
            amount: Quantity of tokens (e.g. 2.5 for 2.5 ETH).
            token_symbol: Ticker like "ETH", "WBTC", "USDC".

        Returns:
            USD value as a float. Returns 0.0 if price fetch fails.
        """
        symbol = token_symbol.upper()

        if symbol in STABLECOINS:
            return amount  # 1:1 with USD

        price = self._get_price(symbol, contract_address=None)
        return amount * price

    # ── Private helpers ────────────────────────────────────────────────────────


    def prefetch_prices(self, symbols: list[str]) -> None:
        """
        Batch-fetch prices for multiple token symbols, chunked to avoid 429 errors.

        The CoinGecko free API allows ~10 requests/minute. We send at most 25 token
        IDs per request, sleeping 1 second between chunks. When a request fails
        we cache a zero price for those tokens so _get_price does not retry them
        immediately (a short-circuit that prevents retry storms).

        Call this ONCE per poll cycle (from run_poll) with all symbols across all
        wallets, rather than once per wallet, to minimise total API calls.

        Args:
            symbols: List of token ticker strings to prefetch prices for.
        """
        CHUNK_SIZE = 25  # CoinGecko handles up to 250 IDs, but 25 is safe
        now = time.time()
        to_fetch: list[tuple[str, str]] = []  # (symbol, coingecko_id)

        for sym in set(symbols):
            upper = sym.upper()
            if upper in STABLECOINS:
                continue
            cached = self._price_cache.get(upper)
            if cached and (now - cached[1]) < PRICE_CACHE_TTL:
                continue  # still fresh
            coin_id = COINGECKO_IDS.get(upper) or self._discovered_ids.get(upper)
            if coin_id:
                to_fetch.append((upper, coin_id))

        if not to_fetch:
            return

        # Split into chunks to stay under rate limits
        for i in range(0, len(to_fetch), CHUNK_SIZE):
            chunk = to_fetch[i:i + CHUNK_SIZE]
            ids_str = ",".join(cid for _, cid in chunk)
            try:
                resp = requests.get(
                    f"{COINGECKO_BASE}/simple/price",
                    params={"ids": ids_str, "vs_currencies": "usd"},
                    timeout=15,
                )
                resp.raise_for_status()
                data = resp.json()
                fetched = 0
                for sym, coin_id in chunk:
                    if coin_id in data and "usd" in data[coin_id]:
                        self._price_cache[sym] = (float(data[coin_id]["usd"]), now)
                        fetched += 1
                    else:
                        # Token returned but no USD price -- cache 0 briefly
                        self._price_cache[sym] = (0.0, now)
                logger.debug("Batch-fetched %d/%d prices", fetched, len(chunk))
            except Exception as exc:
                logger.warning("Batch price fetch failed (chunk %d): %s", i // CHUNK_SIZE + 1, exc)
                # Cache 0 for all tokens in this failed chunk so _get_price
                # does not retry them immediately and cause a retry storm.
                for sym, _ in chunk:
                    if sym not in self._price_cache:
                        self._price_cache[sym] = (0.0, now)
            if i + CHUNK_SIZE < len(to_fetch):
                time.sleep(1)  # be kind to the free tier


    def _get_price(self, symbol: str, contract_address: Optional[str]) -> float:
        """
        Return the current USD price for a token symbol, using a 5-min cache.

        Args:
            symbol: Uppercase token ticker, e.g. "ETH".

        Returns:
            Price in USD. Returns 0.0 on failure.
        """
        now = time.time()
        cached = self._price_cache.get(symbol)
        if cached and (now - cached[1]) < PRICE_CACHE_TTL:
            return cached[0]

        # Check static map first, then runtime-discovered map.
        coin_id: Optional[str] = COINGECKO_IDS.get(symbol) or self._discovered_ids.get(symbol)

        # If still unknown and we have a contract address, try auto-discovery.
        if not coin_id and contract_address:
            coin_id = self._discover_id_by_contract(symbol, contract_address)

        if not coin_id:
            # DEBUG not WARNING: obscure/unlisted tokens are completely normal.
            logger.debug("No CoinGecko mapping for '%s' -- recording as $0", symbol)
            return 0.0

        try:
            resp = requests.get(
                f"{COINGECKO_BASE}/simple/price",
                params={"ids": coin_id, "vs_currencies": "usd"},
                timeout=10,
            )
            resp.raise_for_status()
            data = resp.json()
            price = float(data[coin_id]["usd"])
            self._price_cache[symbol] = (price, now)
            logger.debug("Fetched price: %s = $%.2f", symbol, price)
            return price
        except Exception as exc:
            logger.error("CoinGecko price fetch failed for %s: %s", symbol, exc)
            if cached:
                logger.debug("Using stale cached price for %s", symbol)
                return cached[0]
            # Cache 0 briefly so we do not retry this token on every transaction
            # in the same poll cycle (prevents 429 retry storms).
            self._price_cache[symbol] = (0.0, now)
            return 0.0


    def _discover_id_by_contract(self, symbol: str, contract_address: str) -> Optional[str]:
        """
        Auto-discover a CoinGecko coin ID using the ERC-20 contract address.

        CoinGecko /coins/ethereum/contract/{address} returns full coin metadata
        for any ERC-20 listed on CoinGecko. On success we save the discovered ID
        into _discovered_ids so future lookups for the same symbol need no API call.
        A 404 means the token is not listed -- normal for new, small, or LP tokens.

        Args:
            symbol: Token ticker (used only for logging).
            contract_address: Ethereum ERC-20 contract address.

        Returns:
            CoinGecko coin ID string if found, None otherwise.
        """
        if not contract_address:
            return None
        try:
            resp = requests.get(
                f"{COINGECKO_BASE}/coins/ethereum/contract/{contract_address.lower()}",
                timeout=10,
            )
            if resp.status_code == 404:
                logger.debug(
                    "Token %s (%s...) not listed on CoinGecko -- recording as $0",
                    symbol, contract_address[:10],
                )
                return None
            resp.raise_for_status()
            data = resp.json()
            coin_id: str = data["id"]
            self._discovered_ids[symbol] = coin_id
            logger.info(
                "Auto-discovered CoinGecko ID for %s: '%s' (contract %s...)",
                symbol, coin_id, contract_address[:10],
            )
            return coin_id
        except Exception as exc:
            logger.debug("Contract lookup failed for %s: %s", symbol, exc)
            return None

    def _fetch_normal_txns(self, address: str, limit: int) -> list[dict]:
        """
        Fetch normal (ETH transfer) transactions from Etherscan.

        Args:
            address: Wallet address to query.
            limit: Number of recent transactions to request.

        Returns:
            Raw Etherscan transaction list, or [] on error.
        """
        try:
            resp = requests.get(
                ETHERSCAN_BASE,
                params={
                    "chainid": "1",
                    "module": "account",
                    "action": "txlist",
                    "address": address,
                    "startblock": 0,
                    "endblock": 99999999,
                    "page": 1,
                    "offset": limit,
                    "sort": "desc",
                    "apikey": self._api_key,
                },
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
            if data.get("status") != "1":
                # "0" can mean no transactions (not an error) or a real error
                msg = data.get("message", "")
                result = data.get("result", "")
                if "No transactions found" in str(result) or msg == "No transactions found":
                    return []
                logger.warning("Etherscan normal txns warning for %s: %s — %s", address, msg, result)
                return []
            return data.get("result", [])
        except Exception as exc:
            logger.error("Etherscan normal txns fetch failed for %s: %s", address, exc)
            return []

    def _fetch_erc20_txns(self, address: str, limit: int) -> list[dict]:
        """
        Fetch ERC-20 token transfer events from Etherscan.

        Args:
            address: Wallet address to query.
            limit: Number of recent token transfers to request.

        Returns:
            Raw Etherscan token transfer list, or [] on error.
        """
        try:
            resp = requests.get(
                ETHERSCAN_BASE,
                params={
                    "chainid": "1",
                    "module": "account",
                    "action": "tokentx",
                    "address": address,
                    "startblock": 0,
                    "endblock": 99999999,
                    "page": 1,
                    "offset": limit,
                    "sort": "desc",
                    "apikey": self._api_key,
                },
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
            if data.get("status") != "1":
                msg = data.get("message", "")
                result = data.get("result", "")
                if "No transactions found" in str(result) or msg == "No transactions found":
                    return []
                logger.warning("Etherscan ERC-20 txns warning for %s: %s — %s", address, msg, result)
                return []
            return data.get("result", [])
        except Exception as exc:
            logger.error("Etherscan ERC-20 fetch failed for %s: %s", address, exc)
            return []

    def _parse_eth_txn(self, raw: dict, wallet_address: str) -> Optional[dict]:
        """
        Convert a raw Etherscan normal-txn dict to the Verity standard schema.

        Args:
            raw: Single transaction object from Etherscan's txlist response.
            wallet_address: The wallet we queried (used to determine direction).

        Returns:
            Standard schema dict, or None if the transaction has zero value.
        """
        try:
            value_wei = int(raw.get("value", "0"))
            if value_wei == 0:
                return None  # contract interactions with no ETH transfer

            amount_eth = value_wei / 1e18
            amount_usd = self.get_usd_value(amount_eth, "ETH")
            tx_hash = raw["hash"]
            timestamp = datetime.fromtimestamp(int(raw["timeStamp"]), tz=timezone.utc)
            direction = "out" if raw["from"].lower() == wallet_address.lower() else "in"

            return {
                "chain": "ethereum",
                "wallet_address": wallet_address,
                "wallet_label": self.get_wallet_label(wallet_address),
                "tx_hash": tx_hash,
                "token_symbol": "ETH",
                "amount_native": amount_eth,
                "amount_usd": amount_usd,
                "direction": direction,
                "timestamp": timestamp,
                "explorer_url": f"https://etherscan.io/tx/{tx_hash}",
            }
        except Exception as exc:
            logger.error("Failed to parse ETH transaction: %s — %s", raw.get("hash"), exc)
            return None

    def _parse_erc20_txn(self, raw: dict, wallet_address: str) -> Optional[dict]:
        """
        Convert a raw Etherscan tokentx dict to the Verity standard schema.

        Args:
            raw: Single token transfer object from Etherscan's tokentx response.
            wallet_address: The wallet we queried (used to determine direction).

        Returns:
            Standard schema dict, or None if parsing fails.
        """
        try:
            decimals = int(raw.get("tokenDecimal", "18"))
            value_raw = int(raw.get("value", "0"))
            if value_raw == 0:
                return None

            amount = value_raw / (10 ** decimals)
            symbol = raw.get("tokenSymbol", "UNKNOWN").upper()
            # contractAddress is always present in Etherscan tokentx responses.
            # Passing it enables auto-discovery for tokens not in COINGECKO_IDS.
            contract_address: str = raw.get("contractAddress", "")
            if symbol in STABLECOINS:
                amount_usd = amount
            else:
                price = self._get_price(symbol, contract_address=contract_address)
                amount_usd = amount * price
            tx_hash = raw["hash"]
            timestamp = datetime.fromtimestamp(int(raw["timeStamp"]), tz=timezone.utc)
            direction = "out" if raw["from"].lower() == wallet_address.lower() else "in"

            return {
                "chain": "ethereum",
                "wallet_address": wallet_address,
                "wallet_label": self.get_wallet_label(wallet_address),
                "tx_hash": tx_hash,
                "token_symbol": symbol,
                "amount_native": amount,
                "amount_usd": amount_usd,
                "direction": direction,
                "timestamp": timestamp,
                "explorer_url": f"https://etherscan.io/tx/{tx_hash}",
            }
        except Exception as exc:
            logger.error("Failed to parse ERC-20 transaction: %s — %s", raw.get("hash"), exc)
            return None
