"""Runner for the StockSense test suite (standard library unittest only).

Usage:
    python tests/run_tests.py            # run all tests, exit nonzero on failure
    python tests/run_tests.py -v         # verbose

Equivalent:
    python -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import sys
import unittest


def main() -> int:
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir="tests", pattern="test_*.py")
    runner = unittest.TextTestRunner(verbosity=2 if "-v" in sys.argv else 1)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
