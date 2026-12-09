"""Offline mocked unittest tests for Portfolio and PortfolioStorage."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch, MagicMock

from core.portfolio import (
    Portfolio,
    Holding,
    Transaction,
    TransactionType,
    HoldingStatus,
)
from core.portfolio_storage import (
    save_portfolio,
    load_portfolio,
    delete_portfolio,
    portfolio_exists,
    get_portfolio_info,
    backup_portfolio,
    list_backups,
    restore_backup,
    PortfolioStorageError,
    _get_portfolio_path,
)


class PortfolioTests(unittest.TestCase):
    """Tests for Portfolio, Holding, and Transaction classes."""

    def setUp(self) -> None:
        """Create a basic portfolio for testing."""
        self.portfolio = Portfolio.create("Test Portfolio", "INR", "Test notes")
        self.buy_txn = Transaction.create_buy(
            ticker="RELIANCE.NS",
            exchange="NSE",
            quantity=Decimal("100"),
            price_per_share=Decimal("2500"),
            fees=Decimal("10"),
            taxes=Decimal("5"),
        )
        self.sell_txn = Transaction.create_sell(
            ticker="RELIANCE.NS",
            exchange="NSE",
            quantity=Decimal("50"),
            price_per_share=Decimal("2600"),
            fees=Decimal("10"),
            taxes=Decimal("5"),
        )

    def test_buy_transaction_creation(self) -> None:
        """Test BUY transaction creation and properties."""
        self.assertEqual(self.buy_txn.transaction_type, TransactionType.BUY)
        self.assertEqual(self.buy_txn.quantity, Decimal("100"))
        self.assertEqual(self.buy_txn.price_per_share, Decimal("2500"))
        self.assertEqual(self.buy_txn.total_amount, Decimal("250015"))  # 100*2500 + 10 + 5
        self.assertEqual(self.buy_txn.net_amount, Decimal("250015"))  # positive for BUY

    def test_sell_transaction_creation(self) -> None:
        """Test SELL transaction creation and properties."""
        self.assertEqual(self.sell_txn.transaction_type, TransactionType.SELL)
        self.assertEqual(self.sell_txn.quantity, Decimal("50"))
        self.assertEqual(self.sell_txn.price_per_share, Decimal("2600"))
        self.assertEqual(self.sell_txn.total_amount, Decimal("130015"))  # 50*2600 + 10 + 5
        self.assertEqual(self.sell_txn.net_amount, Decimal("-129985"))  # negative for SELL

    def test_multiple_buys_update_weighted_average_cost(self) -> None:
        """Test multiple BUY transactions update weighted average cost correctly."""
        # First buy: 100 shares at 2500
        txn1 = Transaction.create_buy("RELIANCE.NS", "NSE", Decimal("100"), Decimal("2500"))
        # Second buy: 50 shares at 2600
        txn2 = Transaction.create_buy("RELIANCE.NS", "NSE", Decimal("50"), Decimal("2600"))
        
        holding = Holding.from_transactions("RELIANCE.NS", "NSE", "Reliance", [txn1, txn2])
        
        # Weighted average: (100*2500 + 50*2600) / 150 = 2533.33
        self.assertEqual(holding.quantity, Decimal("150"))
        self.assertEqual(holding.average_cost, Decimal("2533.33"))
        self.assertEqual(holding.total_invested, Decimal("380000"))  # 250000 + 130000

    def test_partial_sell_updates_holding(self) -> None:
        """Test partial SELL updates holding quantity and realized P&L."""
        buy_txn = Transaction.create_buy("RELIANCE.NS", "NSE", Decimal("100"), Decimal("2500"))
        sell_txn = Transaction.create_sell("RELIANCE.NS", "NSE", Decimal("50"), Decimal("2600"))
        
        holding = Holding.from_transactions("RELIANCE.NS", "NSE", "Reliance", [buy_txn, sell_txn])
        
        self.assertEqual(holding.quantity, Decimal("50"))
        # After partial sell, buy lot still exists (not fully consumed), so status is ACTIVE
        self.assertEqual(holding.status, HoldingStatus.ACTIVE)
        # Realized P&L: 50 * (2600 - 2500) = 5000 (fees/taxes not deducted from P&L)
        self.assertEqual(holding.realized_pnl, Decimal("5000.00"))

    def test_full_sell_closes_holding(self) -> None:
        """Test full SELL closes holding (quantity=0, status=CLOSED)."""
        buy_txn = Transaction.create_buy("RELIANCE.NS", "NSE", Decimal("100"), Decimal("2500"))
        sell_txn = Transaction.create_sell("RELIANCE.NS", "NSE", Decimal("100"), Decimal("2600"))
        
        holding = Holding.from_transactions("RELIANCE.NS", "NSE", "Reliance", [buy_txn, sell_txn])
        
        self.assertEqual(holding.quantity, Decimal("0"))
        self.assertEqual(holding.status, HoldingStatus.CLOSED)
        # Buy: 100 * 2500 = 250000, Sell: 100 * 2600 = 260000, P&L = 10000
        self.assertEqual(holding.realized_pnl, Decimal("10000.00"))

    def test_realized_vs_unrealized_pnl(self) -> None:
        """Test realized P&L vs unrealized P&L calculations."""
        buy_txn = Transaction.create_buy("RELIANCE.NS", "NSE", Decimal("100"), Decimal("2500"))
        sell_txn = Transaction.create_sell("RELIANCE.NS", "NSE", Decimal("50"), Decimal("2600"))
        
        holding = Holding.from_transactions("RELIANCE.NS", "NSE", "Reliance", [buy_txn, sell_txn])
        
        # Before price update - no unrealized P&L
        self.assertIsNone(holding.current_value)
        self.assertIsNone(holding.unrealized_pnl)
        self.assertIsNone(holding.total_pnl)
        
        # After price update to 2700
        updated = holding.update_price(Decimal("2700"))
        self.assertEqual(updated.current_value, Decimal("135000"))  # 50 * 2700
        # unrealized = current_value - total_invested = 135000 - 125000 (50 * 2500)
        self.assertEqual(updated.unrealized_pnl, Decimal("10000.00"))
        # realized = 50 * (2600 - 2500) = 5000
        # total = 5000 + 10000 = 15000
        self.assertEqual(updated.total_pnl, Decimal("15000.00"))

    def test_missing_current_price_returns_none(self) -> None:
        """Test graceful handling when current market price is missing/None."""
        buy_txn = Transaction.create_buy("RELIANCE.NS", "NSE", Decimal("100"), Decimal("2500"))
        holding = Holding.from_transactions("RELIANCE.NS", "NSE", "Reliance", [buy_txn])
        
        self.assertIsNone(holding.current_price)
        self.assertIsNone(holding.current_value)
        self.assertIsNone(holding.unrealized_pnl)
        self.assertIsNone(holding.total_pnl)
        self.assertIsNone(holding.pnl_percentage)
        self.assertIsNone(holding.is_profitable)

    def test_portfolio_add_transaction(self) -> None:
        """Test adding transactions to portfolio."""
        portfolio = self.portfolio.add_transaction(self.buy_txn, "Reliance Industries")
        
        self.assertEqual(len(portfolio.holdings), 1)
        holding = portfolio.holdings[0]
        self.assertEqual(holding.ticker, "RELIANCE.NS")
        self.assertEqual(holding.quantity, Decimal("100"))

    def test_portfolio_aggregates_holdings(self) -> None:
        """Test portfolio correctly aggregates multiple transactions."""
        portfolio = self.portfolio
        portfolio = portfolio.add_transaction(self.buy_txn, "Reliance")
        portfolio = portfolio.add_transaction(self.sell_txn, "Reliance")
        
        self.assertEqual(len(portfolio.holdings), 1)
        holding = portfolio.holdings[0]
        self.assertEqual(holding.quantity, Decimal("50"))
        # After partial sell, buy lot still exists (not fully consumed), so status is ACTIVE
        self.assertEqual(holding.status, HoldingStatus.ACTIVE)

    def test_portfolio_multiple_holdings(self) -> None:
        """Test portfolio with multiple different holdings."""
        buy_tcs = Transaction.create_buy("TCS.NS", "NSE", Decimal("50"), Decimal("3500"))
        
        portfolio = self.portfolio
        portfolio = portfolio.add_transaction(self.buy_txn, "Reliance")
        portfolio = portfolio.add_transaction(buy_tcs, "TCS")
        
        self.assertEqual(len(portfolio.holdings), 2)
        # buy_txn: 100*2500 + 10 + 5 = 250015
        # buy_tcs: 50*3500 = 175000
        self.assertEqual(portfolio.total_invested, Decimal("425015"))

    def test_portfolio_total_realized_pnl(self) -> None:
        """Test portfolio total realized P&L."""
        portfolio = self.portfolio
        portfolio = portfolio.add_transaction(self.buy_txn, "Reliance")
        portfolio = portfolio.add_transaction(self.sell_txn, "Reliance")
        
        self.assertEqual(portfolio.total_realized_pnl, Decimal("4985.00"))

    def test_portfolio_unrealized_pnl_with_prices(self) -> None:
        """Test portfolio total unrealized P&L with current prices."""
        portfolio = self.portfolio
        portfolio = portfolio.add_transaction(self.buy_txn, "Reliance")
        portfolio = portfolio.add_transaction(self.sell_txn, "Reliance")
        
        # Update price for the holding
        portfolio = portfolio.update_holding_price("RELIANCE.NS", "NSE", Decimal("2700"))
        
        self.assertIsNotNone(portfolio.total_unrealized_pnl)
        self.assertIsNotNone(portfolio.total_pnl)


class PortfolioStorageTests(unittest.TestCase):
    """Tests for portfolio storage functions with temp directory."""

    def setUp(self) -> None:
        """Create temp directory and patch portfolio path."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        
        # Patch _get_portfolio_path to use temp directory
        self.patcher = patch("core.portfolio_storage._get_portfolio_path")
        self.mock_get_path = self.patcher.start()
        self.mock_get_path.return_value = self.temp_path / "portfolio.json"

    def tearDown(self) -> None:
        """Clean up temp directory and patches."""
        self.patcher.stop()
        self.temp_dir.cleanup()

    def test_save_load_roundtrip(self) -> None:
        """Test save_portfolio / load_portfolio round-trip."""
        portfolio = Portfolio.create("Test Portfolio", "INR", "Notes")
        
        # Add some transactions
        buy_txn = Transaction.create_buy("RELIANCE.NS", "NSE", Decimal("100"), Decimal("2500"))
        portfolio = portfolio.add_transaction(buy_txn, "Reliance Industries")
        
        # Save
        save_portfolio(portfolio)
        
        # Load
        loaded = load_portfolio()
        
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.id, portfolio.id)
        self.assertEqual(loaded.name, "Test Portfolio")
        self.assertEqual(loaded.currency, "INR")
        self.assertEqual(loaded.notes, "Notes")
        self.assertEqual(len(loaded.holdings), 1)
        self.assertEqual(loaded.holdings[0].ticker, "RELIANCE.NS")
        self.assertEqual(loaded.holdings[0].quantity, Decimal("100"))

    def test_portfolio_exists(self) -> None:
        """Test portfolio_exists returns True/False correctly."""
        self.assertFalse(portfolio_exists())
        
        portfolio = Portfolio.create("Test", "INR")
        save_portfolio(portfolio)
        
        self.assertTrue(portfolio_exists())

    def test_delete_portfolio(self) -> None:
        """Test delete_portfolio removes file."""
        portfolio = Portfolio.create("Test", "INR")
        save_portfolio(portfolio)
        
        self.assertTrue(portfolio_exists())
        
        result = delete_portfolio()
        self.assertTrue(result)
        self.assertFalse(portfolio_exists())
        
        # Deleting again returns False
        result = delete_portfolio()
        self.assertFalse(result)

    def test_get_portfolio_info(self) -> None:
        """Test get_portfolio_info returns basic info without full deserialization."""
        self.assertIsNone(get_portfolio_info())
        
        portfolio = Portfolio.create("Test Portfolio", "INR", "Notes")
        save_portfolio(portfolio)
        
        info = get_portfolio_info()
        self.assertIsNotNone(info)
        self.assertEqual(info["name"], "Test Portfolio")
        self.assertEqual(info["currency"], "INR")
        self.assertEqual(info["holdings_count"], 0)

    def test_backup_and_restore(self) -> None:
        """Test backup_portfolio and restore_backup."""
        portfolio = Portfolio.create("Original", "INR")
        buy_txn = Transaction.create_buy("RELIANCE.NS", "NSE", Decimal("100"), Decimal("2500"))
        portfolio = portfolio.add_transaction(buy_txn, "Reliance")
        save_portfolio(portfolio)
        
        # Create backup
        backup_path = backup_portfolio()
        self.assertTrue(backup_path.exists())
        self.assertIn("portfolio_", backup_path.name)
        
        # Modify original
        portfolio2 = Portfolio.create("Modified", "INR")
        save_portfolio(portfolio2)
        
        # Restore from backup
        restored = restore_backup(backup_path)
        self.assertEqual(restored.name, "Original")
        self.assertEqual(len(restored.holdings), 1)
        
        # Current portfolio should now be restored version
        current = load_portfolio()
        self.assertEqual(current.name, "Original")

    def test_list_backups(self) -> None:
        """Test list_backups returns backups with distinct timestamps."""
        portfolio = Portfolio.create("Test", "INR")
        save_portfolio(portfolio)
        
        backup1 = backup_portfolio()
        # Rename backup1 to ensure distinct filename for second backup
        new_name = backup1.with_name("portfolio_20260101_000001.json")
        backup1.rename(new_name)
        backup1 = new_name
        
        backup2 = backup_portfolio()
        
        backups = list_backups()
        self.assertEqual(len(backups), 2)
        self.assertEqual(set(backups), {backup1, backup2})

    def test_missing_portfolio_file_loads_none(self) -> None:
        """Test load_portfolio returns None when file doesn't exist."""
        result = load_portfolio()
        self.assertIsNone(result)

    def test_corrupt_json_raises_storage_error(self) -> None:
        """Test malformed JSON raises PortfolioStorageError."""
        portfolio_path = self.temp_path / "portfolio.json"
        portfolio_path.write_text("not valid json {")
        
        with self.assertRaises(PortfolioStorageError) as cm:
            load_portfolio()
        self.assertIn("corrupted", str(cm.exception).lower())

    def test_invalid_structure_raises_storage_error(self) -> None:
        """Test invalid JSON structure raises PortfolioStorageError."""
        portfolio_path = self.temp_path / "portfolio.json"
        portfolio_path.write_text('{"invalid": "structure"}')
        
        with self.assertRaises(PortfolioStorageError) as cm:
            load_portfolio()
        self.assertIn("invalid", str(cm.exception).lower())

    def test_empty_file_loads_none(self) -> None:
        """Test empty portfolio file returns None."""
        portfolio_path = self.temp_path / "portfolio.json"
        portfolio_path.write_text("")
        
        result = load_portfolio()
        self.assertIsNone(result)

    def test_restore_nonexistent_backup_raises_error(self) -> None:
        """Test restore_backup raises error for missing backup."""
        backup_path = self.temp_path / "nonexistent.json"
        
        with self.assertRaises(PortfolioStorageError) as cm:
            restore_backup(backup_path)
        self.assertIn("not found", str(cm.exception).lower())

    def test_restore_corrupt_backup_raises_error(self) -> None:
        """Test restore_backup raises error for corrupt backup."""
        backup_path = self.temp_path / "backup.json"
        backup_path.write_text("corrupt")
        
        with self.assertRaises(PortfolioStorageError) as cm:
            restore_backup(backup_path)
        self.assertIn("corrupted", str(cm.exception).lower())


class TransactionSerializationTests(unittest.TestCase):
    """Tests for Transaction, Holding, Portfolio serialization."""

    def test_transaction_to_from_dict(self) -> None:
        """Test Transaction serializes and deserializes correctly."""
        txn = Transaction.create_buy(
            "RELIANCE.NS", "NSE", Decimal("100"), Decimal("2500"),
            fees=Decimal("10"), taxes=Decimal("5"),
            notes="Test buy"
        )
        
        data = txn.to_dict()
        restored = Transaction.from_dict(data)
        
        self.assertEqual(restored.id, txn.id)
        self.assertEqual(restored.ticker, "RELIANCE.NS")
        self.assertEqual(restored.quantity, Decimal("100"))
        self.assertEqual(restored.price_per_share, Decimal("2500"))
        self.assertEqual(restored.fees, Decimal("10"))
        self.assertEqual(restored.taxes, Decimal("5"))
        self.assertEqual(restored.notes, "Test buy")

    def test_holding_to_from_dict(self) -> None:
        """Test Holding serializes and deserializes correctly."""
        txn = Transaction.create_buy("RELIANCE.NS", "NSE", Decimal("100"), Decimal("2500"))
        holding = Holding.from_transactions("RELIANCE.NS", "NSE", "Reliance", [txn])
        holding = holding.update_price(Decimal("2600"))
        
        data = holding.to_dict()
        restored = Holding.from_dict(data)
        
        self.assertEqual(restored.ticker, "RELIANCE.NS")
        self.assertEqual(restored.quantity, Decimal("100"))
        self.assertEqual(restored.average_cost, Decimal("2500"))
        self.assertEqual(restored.current_price, Decimal("2600"))

    def test_portfolio_to_from_dict(self) -> None:
        """Test Portfolio serializes and deserializes correctly."""
        portfolio = Portfolio.create("Test", "INR", "Notes")
        buy_txn = Transaction.create_buy("RELIANCE.NS", "NSE", Decimal("100"), Decimal("2500"))
        portfolio = portfolio.add_transaction(buy_txn, "Reliance")
        
        data = portfolio.to_dict()
        restored = Portfolio.from_dict(data)
        
        self.assertEqual(restored.id, portfolio.id)
        self.assertEqual(restored.name, "Test")
        self.assertEqual(restored.currency, "INR")
        self.assertEqual(len(restored.holdings), 1)


if __name__ == "__main__":
    unittest.main()