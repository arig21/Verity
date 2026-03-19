"""
Basic tests for the EthereumConnector.
Run with: pytest tests/
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.connectors.ethereum import EthereumConnector


def test_get_wallet_label_known() -> None:
    """Known whale addresses should return their label, not a shortened address."""
    connector = EthereumConnector(api_key="dummy")
    # Binance cold wallet is in the built-in list
    label = connector.get_wallet_label("0x28C6c06298d514Db089934071355E5743bf21d60")
    assert label != "0x28C6...1d60"  # should be a human-readable name
    assert "Binance" in label


def test_get_wallet_label_unknown() -> None:
    """Unknown addresses should return the shortened 0x1234...5678 format."""
    connector = EthereumConnector(api_key="dummy")
    label = connector.get_wallet_label("0xDeAdBeEf00000000000000000000000000000001")
    assert label == "0xDeAd...0001"


def test_shortened_address_format() -> None:
    """Shortened address must always be exactly 13 chars: 0x + 4 + ... + 4."""
    connector = EthereumConnector(api_key="dummy")
    addr = "0xAbCdEf1234567890AbCdEf1234567890AbCdEf12"
    label = connector.get_wallet_label(addr)
    assert label == f"0x{addr[2:6]}...{addr[-4:]}"
