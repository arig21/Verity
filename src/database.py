"""
database.py — All database operations for Verity.

Uses SQLAlchemy (an ORM — Object Relational Mapper) with SQLite.

WHY SQLALCHEMY INSTEAD OF RAW SQL?
  SQLAlchemy lets you write Python classes instead of raw SQL strings.
  It also makes swapping SQLite → PostgreSQL a one-line change if you
  ever need a production database. You just change the connection string.

WHY SQLITE?
  SQLite is a single file database — no server to run, no install needed.
  It's perfect for a personal analytics tool like Verity. The database
  is stored at data/verity.db by default.
"""

import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Float,
    DateTime,
    UniqueConstraint,
    func,
    desc,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

logger = logging.getLogger(__name__)


# ── ORM model ─────────────────────────────────────────────────────────────────

class Base(DeclarativeBase):
    """SQLAlchemy declarative base — all models inherit from this."""
    pass


class Transaction(Base):
    """
    Represents one whale transaction stored in the database.

    The unique constraint on (chain, tx_hash, wallet_address, token_symbol)
    prevents duplicate rows when the same transaction is polled multiple times.
    We include wallet_address and token_symbol because a single tx_hash can
    appear multiple times if it involves multiple ERC-20 transfers.
    """

    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint("chain", "tx_hash", "wallet_address", "token_symbol",
                         name="uq_txn_identity"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    chain = Column(String(32), nullable=False, index=True)
    wallet_address = Column(String(64), nullable=False, index=True)
    wallet_label = Column(String(128), nullable=False)
    tx_hash = Column(String(128), nullable=False, index=True)
    token_symbol = Column(String(32), nullable=False)
    amount_native = Column(Float, nullable=False)
    amount_usd = Column(Float, nullable=False)
    direction = Column(String(4), nullable=False)   # "in" or "out"
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    explorer_url = Column(String(256), nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    def __repr__(self) -> str:
        return (
            f"<Transaction {self.chain} {self.tx_hash[:10]}... "
            f"{self.direction} {self.amount_native:.4f} {self.token_symbol}>"
        )


# ── Engine / session factory (module-level singletons) ────────────────────────

_engine = None
_SessionFactory = None


def init_db(db_path: str = "data/verity.db") -> None:
    """
    Initialise the SQLite database and create all tables if they don't exist.

    Call this once at startup before using any other database functions.
    Safe to call multiple times — it won't overwrite existing data.

    Args:
        db_path: Relative or absolute path to the SQLite file.
                 The parent directory must already exist.
    """
    global _engine, _SessionFactory

    # sqlite:///path/to/file uses a relative path from cwd.
    connection_string = f"sqlite:///{db_path}"
    _engine = create_engine(connection_string, echo=False)
    _SessionFactory = sessionmaker(bind=_engine)

    Base.metadata.create_all(_engine)
    logger.info("Database initialised at %s", db_path)


def _get_session() -> Session:
    """Return a new SQLAlchemy session. Raises if init_db() hasn't been called."""
    if _SessionFactory is None:
        raise RuntimeError("Database not initialised. Call init_db() first.")
    return _SessionFactory()


# ── Public functions ───────────────────────────────────────────────────────────

def save_transaction(tx: dict) -> bool:
    """
    Save one transaction to the database, silently skipping duplicates.

    A transaction is considered a duplicate if the combination of
    (chain, tx_hash, wallet_address, token_symbol) already exists.

    Args:
        tx: Transaction dict in the standard Verity schema.

    Returns:
        True if the transaction was newly inserted, False if it was a duplicate.
    """
    with _get_session() as session:
        try:
            record = Transaction(
                chain=tx["chain"],
                wallet_address=tx["wallet_address"],
                wallet_label=tx["wallet_label"],
                tx_hash=tx["tx_hash"],
                token_symbol=tx["token_symbol"],
                amount_native=tx["amount_native"],
                amount_usd=tx["amount_usd"],
                direction=tx["direction"],
                timestamp=tx["timestamp"],
                explorer_url=tx["explorer_url"],
            )
            session.add(record)
            session.commit()
            return True
        except Exception as exc:
            session.rollback()
            # IntegrityError means unique constraint violation = duplicate
            if "UNIQUE constraint failed" in str(exc):
                return False
            logger.error("Failed to save transaction %s: %s", tx.get("tx_hash"), exc)
            return False


def get_recent(limit: int = 50) -> list[Transaction]:
    """
    Return the most recently seen transactions, newest first.

    Args:
        limit: Maximum number of rows to return.

    Returns:
        List of Transaction ORM objects.
    """
    with _get_session() as session:
        return (
            session.query(Transaction)
            .order_by(desc(Transaction.timestamp))
            .limit(limit)
            .all()
        )


def get_by_wallet(address: str) -> list[Transaction]:
    """
    Return all stored transactions for a specific wallet address.

    Args:
        address: Full Ethereum address to filter by.

    Returns:
        List of Transaction ORM objects, newest first.
    """
    with _get_session() as session:
        return (
            session.query(Transaction)
            .filter(Transaction.wallet_address == address)
            .order_by(desc(Transaction.timestamp))
            .all()
        )


def get_stats() -> dict:
    """
    Return aggregate statistics across all stored transactions.

    Returns:
        Dict with keys:
          total_count     — total transactions in the database
          total_volume_usd — sum of all amount_usd values
          most_active_wallet_24h — address with the most txns in last 24 hours
          most_active_label_24h  — human label for that wallet
    """
    with _get_session() as session:
        total_count: int = session.query(func.count(Transaction.id)).scalar() or 0
        total_volume: float = session.query(func.sum(Transaction.amount_usd)).scalar() or 0.0

        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        active_row = (
            session.query(
                Transaction.wallet_address,
                Transaction.wallet_label,
                func.count(Transaction.id).label("cnt"),
            )
            .filter(Transaction.timestamp >= cutoff)
            .group_by(Transaction.wallet_address)
            .order_by(desc("cnt"))
            .first()
        )

        return {
            "total_count": total_count,
            "total_volume_usd": total_volume,
            "most_active_wallet_24h": active_row.wallet_address if active_row else None,
            "most_active_label_24h": active_row.wallet_label if active_row else None,
        }
