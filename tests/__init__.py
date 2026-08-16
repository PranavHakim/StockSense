"""StockSense test suite (v0.3 stabilization safety net).

These tests use only the Python standard library (``unittest``) so they
run without adding any dependency. They avoid live network calls by
mocking ``yfinance`` and ``requests`` where the feature reaches out to
the network.

Run the whole suite with:

    python -m unittest discover -s tests -p "test_*.py"
"""
