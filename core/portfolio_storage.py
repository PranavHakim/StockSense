"""Portfolio persistence with JSON storage and atomic writes."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

from core.portfolio import Portfolio, Holding, Transaction
from core.settings import get_settings


logger = logging.getLogger(__name__)


class PortfolioStorageError(Exception):
    """Exception raised for portfolio storage errors."""
    pass


def _get_portfolio_path() -> Path:
    """Get the portfolio file path from settings."""
    settings = get_settings()
    return Path(settings.portfolio_file_path).expanduser().resolve()


def _ensure_portfolio_dir() -> None:
    """Ensure the portfolio directory exists."""
    portfolio_path = _get_portfolio_path()
    portfolio_path.parent.mkdir(parents=True, exist_ok=True)


def save_portfolio(portfolio: Portfolio) -> None:
    """Save portfolio to JSON file with atomic write.

    Uses a temporary file + atomic rename to prevent corruption
    on crash or power loss.
    """
    _ensure_portfolio_dir()
    portfolio_path = _get_portfolio_path()

    # Serialize portfolio
    data = portfolio.to_dict()
    json_str = json.dumps(data, indent=2, ensure_ascii=False)

    # Atomic write: write to temp file, then rename
    temp_fd = None
    try:
        # Create temp file in same directory for atomic rename
        with tempfile.NamedTemporaryFile(
            mode='w',
            encoding='utf-8',
            dir=portfolio_path.parent,
            delete=False,
            suffix='.tmp',
        ) as temp_file:
            temp_fd = temp_file.fileno()
            temp_file.write(json_str)
            temp_file.flush()
            os.fsync(temp_fd)  # Force to disk

        # Atomic rename (replaces existing file on POSIX and Windows)
        os.replace(temp_file.name, portfolio_path)

        logger.info(f"Portfolio saved: {portfolio.name} ({len(portfolio.holdings)} holdings)")

    except OSError as e:
        # Clean up temp file on failure
        try:
            if temp_fd is not None:
                os.close(temp_fd)
            temp_path = Path(temp_file.name)
            if temp_path.exists():
                temp_path.unlink()
        except (OSError, NameError):
            pass
        logger.exception("Failed to save portfolio")
        raise PortfolioStorageError(f"Could not save portfolio: {e}") from e
    except Exception as e:
        logger.exception("Unexpected error saving portfolio")
        raise PortfolioStorageError(f"Unexpected error saving portfolio: {e}") from e


def load_portfolio() -> Portfolio | None:
    """Load portfolio from JSON file.

    Returns None if file doesn't exist or is empty.
    Returns Portfolio if successful.
    Raises PortfolioStorageError on corruption/invalid data.
    """
    portfolio_path = _get_portfolio_path()

    if not portfolio_path.exists():
        return None

    try:
        with open(portfolio_path, 'r', encoding='utf-8') as f:
            content = f.read().strip()

        if not content:
            logger.info("Portfolio file is empty, returning None")
            return None

        data = json.loads(content)
        portfolio = Portfolio.from_dict(data)

        logger.info(f"Portfolio loaded: {portfolio.name} ({len(portfolio.holdings)} holdings)")
        return portfolio

    except json.JSONDecodeError as e:
        logger.exception("Portfolio file contains invalid JSON")
        raise PortfolioStorageError(f"Portfolio file is corrupted: {e}") from e
    except (KeyError, ValueError, TypeError) as e:
        logger.exception("Portfolio file has invalid structure")
        raise PortfolioStorageError(f"Portfolio data is invalid: {e}") from e
    except OSError as e:
        logger.exception("Failed to read portfolio file")
        raise PortfolioStorageError(f"Could not read portfolio: {e}") from e


def delete_portfolio() -> bool:
    """Delete the portfolio file.

    Returns True if file was deleted, False if it didn't exist.
    """
    portfolio_path = _get_portfolio_path()

    if not portfolio_path.exists():
        return False

    try:
        portfolio_path.unlink()
        logger.info("Portfolio file deleted")
        return True
    except OSError as e:
        logger.exception("Failed to delete portfolio file")
        raise PortfolioStorageError(f"Could not delete portfolio: {e}") from e


def portfolio_exists() -> bool:
    """Check if a portfolio file exists and is non-empty."""
    portfolio_path = _get_portfolio_path()
    if not portfolio_path.exists():
        return False
    try:
        return portfolio_path.stat().st_size > 0
    except OSError:
        return False


def get_portfolio_info() -> dict[str, Any] | None:
    """Get basic portfolio info without full deserialization.

    Returns dict with id, name, holdings_count, created_at, updated_at
    or None if no portfolio exists.
    """
    portfolio_path = _get_portfolio_path()

    if not portfolio_path.exists():
        return None

    try:
        with open(portfolio_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        return {
            "id": data.get("id"),
            "name": data.get("name"),
            "holdings_count": len(data.get("holdings", [])),
            "created_at": data.get("created_at"),
            "updated_at": data.get("updated_at"),
            "currency": data.get("currency", "INR"),
        }
    except (json.JSONDecodeError, OSError, KeyError) as e:
        logger.warning(f"Could not read portfolio info: {e}")
        return None


def backup_portfolio(backup_dir: Path | None = None) -> Path:
    """Create a backup copy of the portfolio.

    Args:
        backup_dir: Directory to store backup. Defaults to portfolio directory/backups/

    Returns:
        Path to the created backup file.
    """
    portfolio_path = _get_portfolio_path()

    if not portfolio_path.exists():
        raise PortfolioStorageError("No portfolio to backup")

    if backup_dir is None:
        backup_dir = portfolio_path.parent / "backups"

    backup_dir.mkdir(parents=True, exist_ok=True)

    # Generate backup filename with timestamp
    from datetime import datetime
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_name = f"{portfolio_path.stem}_{timestamp}{portfolio_path.suffix}"
    backup_path = backup_dir / backup_name

    try:
        # Copy file
        import shutil
        shutil.copy2(portfolio_path, backup_path)
        logger.info(f"Portfolio backed up to: {backup_path}")
        return backup_path
    except OSError as e:
        logger.exception("Failed to create portfolio backup")
        raise PortfolioStorageError(f"Could not create backup: {e}") from e


def list_backups(backup_dir: Path | None = None) -> list[Path]:
    """List available portfolio backups, newest first."""
    if backup_dir is None:
        portfolio_path = _get_portfolio_path()
        backup_dir = portfolio_path.parent / "backups"

    if not backup_dir.exists():
        return []

    try:
        backups = list(backup_dir.glob("portfolio_*.json"))
        backups.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return backups
    except OSError:
        return []


def restore_backup(backup_path: Path) -> Portfolio:
    """Restore portfolio from a backup file.

    Args:
        backup_path: Path to the backup file.

    Returns:
        The restored Portfolio object (also saves it as current portfolio).
    """
    if not backup_path.exists():
        raise PortfolioStorageError(f"Backup file not found: {backup_path}")

    try:
        with open(backup_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        portfolio = Portfolio.from_dict(data)
        save_portfolio(portfolio)  # Save as current
        logger.info(f"Portfolio restored from backup: {backup_path}")
        return portfolio

    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as e:
        logger.exception("Backup file is invalid")
        raise PortfolioStorageError(f"Backup is corrupted: {e}") from e
    except OSError as e:
        logger.exception("Failed to read backup file")
        raise PortfolioStorageError(f"Could not read backup: {e}") from e


def migrate_portfolio_v1_to_v2() -> bool:
    """Migrate legacy portfolio format (if any) to current version.

    Returns True if migration was performed, False if not needed.
    """
    # Placeholder for future migrations
    # Could detect old format and convert
    return False