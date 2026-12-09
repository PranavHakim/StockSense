"""Portfolio data models for StockSense.

Defines Holding, Transaction, and Portfolio dataclasses with
validation, serialization, and calculation methods.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from typing import Any


class TransactionType(Enum):
    """Transaction type enumeration."""
    BUY = "BUY"
    SELL = "SELL"
    DIVIDEND = "DIVIDEND"
    SPLIT = "SPLIT"
    BONUS = "BONUS"
    TRANSFER_IN = "TRANSFER_IN"
    TRANSFER_OUT = "TRANSFER_OUT"


class HoldingStatus(Enum):
    """Current status of a holding."""
    ACTIVE = "ACTIVE"      # Currently held
    CLOSED = "CLOSED"      # Fully sold
    PARTIAL = "PARTIAL"    # Partially sold


@dataclass(frozen=True, slots=True)
class Transaction:
    """Represents a single portfolio transaction.

    Immutable record of a buy/sell/dividend/etc. event.
    """
    id: str
    ticker: str
    exchange: str
    transaction_type: TransactionType
    quantity: Decimal
    price_per_share: Decimal
    fees: Decimal
    taxes: Decimal
    date: datetime
    notes: str = ""

    def __post_init__(self) -> None:
        """Validate transaction data."""
        if self.quantity <= 0:
            raise ValueError("Quantity must be positive")
        if self.price_per_share < 0:
            raise ValueError("Price per share cannot be negative")
        if self.fees < 0:
            raise ValueError("Fees cannot be negative")
        if self.taxes < 0:
            raise ValueError("Taxes cannot be negative")
        if self.date.tzinfo is None:
            # Assume UTC if no timezone
            object.__setattr__(self, 'date', self.date.replace(tzinfo=timezone.utc))

    @property
    def total_amount(self) -> Decimal:
        """Total transaction value including fees and taxes."""
        base = self.quantity * self.price_per_share
        return base + self.fees + self.taxes

    @property
    def net_amount(self) -> Decimal:
        """Net amount (positive for buy/dividend, negative for sell)."""
        base = self.quantity * self.price_per_share
        if self.transaction_type in (TransactionType.BUY, TransactionType.DIVIDEND,
                                      TransactionType.TRANSFER_IN):
            return base + self.fees + self.taxes
        elif self.transaction_type in (TransactionType.SELL, TransactionType.TRANSFER_OUT):
            return -(base - self.fees - self.taxes)
        return Decimal('0')

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary for JSON storage."""
        return {
            "id": self.id,
            "ticker": self.ticker,
            "exchange": self.exchange,
            "transaction_type": self.transaction_type.value,
            "quantity": str(self.quantity),
            "price_per_share": str(self.price_per_share),
            "fees": str(self.fees),
            "taxes": str(self.taxes),
            "date": self.date.isoformat(),
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Transaction:
        """Deserialize from dictionary."""
        return cls(
            id=data["id"],
            ticker=data["ticker"],
            exchange=data["exchange"],
            transaction_type=TransactionType(data["transaction_type"]),
            quantity=Decimal(data["quantity"]),
            price_per_share=Decimal(data["price_per_share"]),
            fees=Decimal(data["fees"]),
            taxes=Decimal(data["taxes"]),
            date=datetime.fromisoformat(data["date"]),
            notes=data.get("notes", ""),
        )

    @classmethod
    def create_buy(
        cls,
        ticker: str,
        exchange: str,
        quantity: Decimal,
        price_per_share: Decimal,
        fees: Decimal = Decimal('0'),
        taxes: Decimal = Decimal('0'),
        date: datetime | None = None,
        notes: str = "",
    ) -> Transaction:
        """Factory for buy transactions."""
        return cls(
            id=str(uuid.uuid4())[:8],
            ticker=ticker.upper(),
            exchange=exchange.upper(),
            transaction_type=TransactionType.BUY,
            quantity=quantity,
            price_per_share=price_per_share,
            fees=fees,
            taxes=taxes,
            date=date or datetime.now(timezone.utc),
            notes=notes,
        )

    @classmethod
    def create_sell(
        cls,
        ticker: str,
        exchange: str,
        quantity: Decimal,
        price_per_share: Decimal,
        fees: Decimal = Decimal('0'),
        taxes: Decimal = Decimal('0'),
        date: datetime | None = None,
        notes: str = "",
    ) -> Transaction:
        """Factory for sell transactions."""
        return cls(
            id=str(uuid.uuid4())[:8],
            ticker=ticker.upper(),
            exchange=exchange.upper(),
            transaction_type=TransactionType.SELL,
            quantity=quantity,
            price_per_share=price_per_share,
            fees=fees,
            taxes=taxes,
            date=date or datetime.now(timezone.utc),
            notes=notes,
        )


@dataclass(frozen=True, slots=True)
class Holding:
    """Represents a current holding in the portfolio.

    Aggregates multiple transactions into a single position.
    """
    ticker: str
    exchange: str
    company_name: str
    quantity: Decimal
    average_cost: Decimal
    total_invested: Decimal
    realized_pnl: Decimal
    first_buy_date: datetime
    last_transaction_date: datetime
    transactions: tuple[Transaction, ...] = field(default_factory=tuple)
    status: HoldingStatus = HoldingStatus.ACTIVE
    current_price: Decimal | None = None
    current_price_date: datetime | None = None

    def __post_init__(self) -> None:
        """Validate holding data."""
        if self.quantity < 0:
            raise ValueError("Quantity cannot be negative")
        if self.average_cost < 0:
            raise ValueError("Average cost cannot be negative")
        if self.total_invested < 0:
            raise ValueError("Total invested cannot be negative")
        if self.first_buy_date.tzinfo is None:
            object.__setattr__(self, 'first_buy_date', self.first_buy_date.replace(tzinfo=timezone.utc))
        if self.last_transaction_date.tzinfo is None:
            object.__setattr__(self, 'last_transaction_date', self.last_transaction_date.replace(tzinfo=timezone.utc))
        if self.current_price_date and self.current_price_date.tzinfo is None:
            object.__setattr__(self, 'current_price_date', self.current_price_date.replace(tzinfo=timezone.utc))

    @property
    def current_value(self) -> Decimal | None:
        """Current market value of the holding."""
        if self.current_price is None or self.quantity == 0:
            return None
        return self.quantity * self.current_price

    @property
    def unrealized_pnl(self) -> Decimal | None:
        """Unrealized profit/loss."""
        if self.current_value is None:
            return None
        return self.current_value - self.total_invested

    @property
    def total_pnl(self) -> Decimal | None:
        """Total profit/loss (realized + unrealized)."""
        unrealized = self.unrealized_pnl
        if unrealized is None:
            return None
        return self.realized_pnl + unrealized

    @property
    def pnl_percentage(self) -> Decimal | None:
        """Total P&L as percentage of invested capital."""
        if self.total_invested == 0 or self.total_pnl is None:
            return None
        return (self.total_pnl / self.total_invested) * Decimal('100')

    @property
    def unrealized_pnl_percentage(self) -> Decimal | None:
        """Unrealized P&L as percentage."""
        if self.total_invested == 0 or self.unrealized_pnl is None:
            return None
        return (self.unrealized_pnl / self.total_invested) * Decimal('100')

    @property
    def is_profitable(self) -> bool | None:
        """Whether the holding is currently profitable."""
        if self.total_pnl is None:
            return None
        return self.total_pnl > 0

    def update_price(self, price: Decimal, price_date: datetime | None = None) -> Holding:
        """Return a new holding with updated current price."""
        return Holding(
            ticker=self.ticker,
            exchange=self.exchange,
            company_name=self.company_name,
            quantity=self.quantity,
            average_cost=self.average_cost,
            total_invested=self.total_invested,
            realized_pnl=self.realized_pnl,
            first_buy_date=self.first_buy_date,
            last_transaction_date=self.last_transaction_date,
            transactions=self.transactions,
            status=self.status,
            current_price=price,
            current_price_date=price_date or datetime.now(timezone.utc),
        )

    def add_transaction(self, transaction: Transaction) -> Holding:
        """Add a transaction and return updated holding (for building)."""
        # This is used during aggregation from transactions
        new_transactions = self.transactions + (transaction,)
        # Recalculate from all transactions
        return Holding.from_transactions(
            ticker=self.ticker,
            exchange=self.exchange,
            company_name=self.company_name,
            transactions=list(new_transactions),
        )

    @classmethod
    def from_transactions(
        cls,
        ticker: str,
        exchange: str,
        company_name: str,
        transactions: list[Transaction],
    ) -> Holding:
        """Build a holding by aggregating transactions.

        Uses FIFO (First In, First Out) for cost basis calculation.
        """
        if not transactions:
            raise ValueError("Cannot create holding from empty transactions")

        ticker = ticker.upper()
        exchange = exchange.upper()

        # Filter and sort transactions by date
        sorted_txns = sorted(transactions, key=lambda t: t.date)

        # Track buy lots for FIFO cost basis
        buy_lots: list[tuple[Decimal, Decimal]] = []  # (quantity, cost_per_share)
        total_quantity = Decimal('0')
        total_invested = Decimal('0')
        realized_pnl = Decimal('0')
        first_buy_date = None
        last_transaction_date = sorted_txns[-1].date

        for txn in sorted_txns:
            if txn.transaction_type == TransactionType.BUY:
                if first_buy_date is None:
                    first_buy_date = txn.date
                # Add to buy lots
                buy_lots.append((txn.quantity, txn.price_per_share))
                total_quantity += txn.quantity
                total_invested += txn.total_amount

            elif txn.transaction_type == TransactionType.SELL:
                sell_quantity = txn.quantity
                sell_price = txn.price_per_share
                sell_fees = txn.fees + txn.taxes

                # FIFO: consume from oldest buy lots
                remaining_sell = sell_quantity
                for i, (lot_qty, lot_cost) in enumerate(buy_lots):
                    if remaining_sell <= 0:
                        break
                    consumed = min(lot_qty, remaining_sell)
                    # Realized P&L for this lot
                    lot_proceeds = consumed * sell_price
                    lot_cost_basis = consumed * lot_cost
                    lot_pnl = lot_proceeds - lot_cost_basis - (sell_fees * consumed / sell_quantity)
                    realized_pnl += lot_pnl

                    # Update lot
                    if consumed == lot_qty:
                        buy_lots[i] = (Decimal('0'), lot_cost)
                    else:
                        buy_lots[i] = (lot_qty - consumed, lot_cost)
                    remaining_sell -= consumed

                total_quantity -= sell_quantity
                total_invested -= sum(qty * cost for qty, cost in buy_lots)

                # Remove empty lots
                buy_lots = [(q, c) for q, c in buy_lots if q > 0]

            elif txn.transaction_type == TransactionType.DIVIDEND:
                # Dividends reduce cost basis (or add to realized P&L)
                realized_pnl += txn.total_amount

        # Calculate weighted average cost
        if total_quantity > 0 and buy_lots:
            weighted_cost = sum(qty * cost for qty, cost in buy_lots) / total_quantity
            average_cost = weighted_cost.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        else:
            average_cost = Decimal('0')

        # Determine status
        if total_quantity == 0:
            status = HoldingStatus.CLOSED
        elif len(buy_lots) < len([t for t in sorted_txns if t.transaction_type == TransactionType.BUY]):
            status = HoldingStatus.PARTIAL
        else:
            status = HoldingStatus.ACTIVE

        return cls(
            ticker=ticker,
            exchange=exchange,
            company_name=company_name,
            quantity=total_quantity,
            average_cost=average_cost,
            total_invested=total_invested.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            realized_pnl=realized_pnl.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
            first_buy_date=first_buy_date or sorted_txns[0].date,
            last_transaction_date=last_transaction_date,
            transactions=tuple(sorted_txns),
            status=status,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary for JSON storage."""
        return {
            "ticker": self.ticker,
            "exchange": self.exchange,
            "company_name": self.company_name,
            "quantity": str(self.quantity),
            "average_cost": str(self.average_cost),
            "total_invested": str(self.total_invested),
            "realized_pnl": str(self.realized_pnl),
            "first_buy_date": self.first_buy_date.isoformat(),
            "last_transaction_date": self.last_transaction_date.isoformat(),
            "transactions": [txn.to_dict() for txn in self.transactions],
            "status": self.status.value,
            "current_price": str(self.current_price) if self.current_price else None,
            "current_price_date": self.current_price_date.isoformat() if self.current_price_date else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Holding:
        """Deserialize from dictionary."""
        transactions = tuple(
            Transaction.from_dict(txn_data) for txn_data in data.get("transactions", [])
        )
        return cls(
            ticker=data["ticker"],
            exchange=data["exchange"],
            company_name=data["company_name"],
            quantity=Decimal(data["quantity"]),
            average_cost=Decimal(data["average_cost"]),
            total_invested=Decimal(data["total_invested"]),
            realized_pnl=Decimal(data["realized_pnl"]),
            first_buy_date=datetime.fromisoformat(data["first_buy_date"]),
            last_transaction_date=datetime.fromisoformat(data["last_transaction_date"]),
            transactions=transactions,
            status=HoldingStatus(data.get("status", "ACTIVE")),
            current_price=Decimal(data["current_price"]) if data.get("current_price") else None,
            current_price_date=datetime.fromisoformat(data["current_price_date"]) if data.get("current_price_date") else None,
        )


@dataclass(frozen=True, slots=True)
class Portfolio:
    """Complete portfolio containing all holdings and metadata."""
    id: str
    name: str
    holdings: tuple[Holding, ...] = field(default_factory=tuple)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    currency: str = "INR"
    notes: str = ""

    def __post_init__(self) -> None:
        if self.created_at.tzinfo is None:
            object.__setattr__(self, 'created_at', self.created_at.replace(tzinfo=timezone.utc))
        if self.updated_at.tzinfo is None:
            object.__setattr__(self, 'updated_at', self.updated_at.replace(tzinfo=timezone.utc))

    @property
    def total_invested(self) -> Decimal:
        """Total capital invested across all active holdings."""
        return sum(
            h.total_invested for h in self.holdings
            if h.status != HoldingStatus.CLOSED
        )

    @property
    def total_current_value(self) -> Decimal | None:
        """Total current market value of all active holdings."""
        values = [h.current_value for h in self.holdings
                  if h.status != HoldingStatus.CLOSED and h.current_value is not None]
        if not values:
            return None
        return sum(values)

    @property
    def total_realized_pnl(self) -> Decimal:
        """Total realized P&L across all holdings."""
        return sum(h.realized_pnl for h in self.holdings)

    @property
    def total_unrealized_pnl(self) -> Decimal | None:
        """Total unrealized P&L across all active holdings."""
        pnls = [h.unrealized_pnl for h in self.holdings
                if h.status != HoldingStatus.CLOSED and h.unrealized_pnl is not None]
        if not pnls:
            return None
        return sum(pnls)

    @property
    def total_pnl(self) -> Decimal | None:
        """Total P&L (realized + unrealized)."""
        unrealized = self.total_unrealized_pnl
        if unrealized is None:
            return None
        return self.total_realized_pnl + unrealized

    @property
    def overall_pnl_percentage(self) -> Decimal | None:
        """Overall P&L percentage."""
        if self.total_invested == 0 or self.total_pnl is None:
            return None
        return (self.total_pnl / self.total_invested) * Decimal('100')

    @property
    def active_holdings(self) -> list[Holding]:
        """Get only active/partial holdings."""
        return [h for h in self.holdings if h.status != HoldingStatus.CLOSED]

    @property
    def closed_holdings(self) -> list[Holding]:
        """Get closed holdings."""
        return [h for h in self.holdings if h.status == HoldingStatus.CLOSED]

    def get_holding(self, ticker: str, exchange: str) -> Holding | None:
        """Find a holding by ticker and exchange."""
        for h in self.holdings:
            if h.ticker == ticker.upper() and h.exchange == exchange.upper():
                return h
        return None

    def update_holding_price(self, ticker: str, exchange: str, price: Decimal) -> Portfolio:
        """Return a new portfolio with updated price for a holding."""
        new_holdings = []
        for h in self.holdings:
            if h.ticker == ticker.upper() and h.exchange == exchange.upper():
                new_holdings.append(h.update_price(price))
            else:
                new_holdings.append(h)
        return Portfolio(
            id=self.id,
            name=self.name,
            holdings=tuple(new_holdings),
            created_at=self.created_at,
            updated_at=datetime.now(timezone.utc),
            currency=self.currency,
            notes=self.notes,
        )

    def add_transaction(self, transaction: Transaction, company_name: str | None = None) -> Portfolio:
        """Add a transaction and return updated portfolio."""
        existing = self.get_holding(transaction.ticker, transaction.exchange)
        
        if existing:
            new_holding = existing.add_transaction(transaction)
        else:
            # Create new holding from this transaction
            new_holding = Holding.from_transactions(
                ticker=transaction.ticker,
                exchange=transaction.exchange,
                company_name=company_name or transaction.ticker,
                transactions=[transaction],
            )

        new_holdings = []
        for h in self.holdings:
            if h.ticker == new_holding.ticker and h.exchange == new_holding.exchange:
                new_holdings.append(new_holding)
            else:
                new_holdings.append(h)
        
        if existing is None:
            new_holdings.append(new_holding)

        return Portfolio(
            id=self.id,
            name=self.name,
            holdings=tuple(new_holdings),
            created_at=self.created_at,
            updated_at=datetime.now(timezone.utc),
            currency=self.currency,
            notes=self.notes,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary for JSON storage."""
        return {
            "id": self.id,
            "name": self.name,
            "holdings": [h.to_dict() for h in self.holdings],
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "currency": self.currency,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Portfolio:
        """Deserialize from dictionary."""
        holdings = tuple(Holding.from_dict(h) for h in data.get("holdings", []))
        return cls(
            id=data["id"],
            name=data["name"],
            holdings=holdings,
            created_at=datetime.fromisoformat(data["created_at"]),
            updated_at=datetime.fromisoformat(data["updated_at"]),
            currency=data.get("currency", "INR"),
            notes=data.get("notes", ""),
        )

    @classmethod
    def create(cls, name: str, currency: str = "INR", notes: str = "") -> Portfolio:
        """Create a new empty portfolio."""
        return cls(
            id=str(uuid.uuid4())[:8],
            name=name,
            currency=currency,
            notes=notes,
        )