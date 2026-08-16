"""Local company search for NSE and BSE listed stocks."""

from __future__ import annotations

import csv
import difflib
import random
import re
from dataclasses import dataclass
from pathlib import Path

from utils.paths import data_file


COMPANY_DATABASE_PATH = data_file("companies.csv")
MAX_SEARCH_RESULTS = 50

IGNORED_WORDS = {
    "LTD",
    "LIMITED",
    "PRIVATE",
    "PVT",
    "LLP",
    "PLC",
    "CO",
    "COMPANY",
    "CORPORATION",
    "CORP",
    "INDUSTRIES",
    "INDUSTRY",
}


class CompanySearchError(Exception):
    """Raised when the local company database cannot be loaded."""


@dataclass(frozen=True, slots=True)
class ListedCompany:
    """A listed company from the local StockSense database."""

    company_name: str
    ticker: str
    exchange: str

    @property
    def yahoo_ticker(self) -> str:
        """Return the ticker format expected by Yahoo Finance."""
        suffix = ".BO" if self.exchange.upper() == "BSE" else ".NS"
        return f"{self.ticker}{suffix}"

    @property
    def display_name(self) -> str:
        """Return a compact label for search result lists."""
        return f"{self.company_name} ({self.ticker}, {self.exchange})"


class CompanySearchEngine:
    """Fast in-memory search over the local company database."""

    def __init__(self, companies: list[ListedCompany]) -> None:
        self._companies = companies
        self._index = [
            (
                company,
                company.company_name.upper(),
                _normalize_search_text(company.company_name),
                _normalize_search_text(company.ticker),
            )
            for company in companies
        ]

    @classmethod
    def load_from_csv(
        cls,
        path: str | Path = COMPANY_DATABASE_PATH,
    ) -> "CompanySearchEngine":
        """Load listed companies from CSV once at application startup."""
        csv_path = Path(path)
        if not csv_path.exists():
            raise CompanySearchError(
                f"Company database was not found at {csv_path}."
            )

        companies: list[ListedCompany] = []
        try:
            with csv_path.open("r", newline="", encoding="utf-8") as csv_file:
                reader = csv.DictReader(csv_file)
                for row in reader:
                    company_name = (row.get("Company Name") or "").strip()
                    ticker = (row.get("Ticker") or "").strip().upper()
                    exchange = (row.get("Exchange") or "").strip().upper()

                    if company_name and ticker and exchange in {"NSE", "BSE"}:
                        companies.append(
                            ListedCompany(
                                company_name=company_name,
                                ticker=ticker,
                                exchange=exchange,
                            )
                        )

        except OSError as exc:
            raise CompanySearchError(
                f"Could not read company database: {exc}"
            ) from exc

        if not companies:
            raise CompanySearchError("Company database is empty.")

        return cls(companies)

    def get_random_examples(self, count: int = 6) -> list[str]:
        """Return random company names for the Examples panel."""
        return random.sample(
            [company.company_name for company in self._companies],
            min(count, len(self._companies)),
        )

    def get_suggestions(
        self,
        query: str,
        limit: int = 5,
    ) -> list[str]:
        """Return similar company names."""
        company_names = [company.company_name for company in self._companies]
        return difflib.get_close_matches(
            query,
            company_names,
            n=limit,
            cutoff=0.55,
        )

    def search(
        self,
        query: str,
        exchange: str = "BOTH",
        limit: int = MAX_SEARCH_RESULTS,
    ) -> list[ListedCompany]:
        """Search by company name or ticker using case-insensitive partial matching."""

        cleaned_query = _normalize_search_text(query)
        if not cleaned_query:
            return []

        scored_matches: list[tuple[int, str, ListedCompany]] = []

        for company, company_name, company_text, ticker_text in self._index:
            if exchange != "BOTH" and company.exchange != exchange:
                continue

            score = _match_score(
                cleaned_query,
                company_name,
                company_text,
                ticker_text,
            )

            if score is not None:
                scored_matches.append(
                    (score, company.company_name.upper(), company)
                )

        scored_matches.sort(
            key=lambda item: (
                item[0],
                item[1],
                item[2].exchange,
            )
        )

        return [
            company
            for _, _, company in scored_matches[:limit]
        ]

    def __len__(self) -> int:
        """Return the number of loaded companies."""
        return len(self._companies)


def _normalize_search_text(value: str) -> str:
    """Normalize text for forgiving stock search."""
    return re.sub(r"[^A-Z0-9]", "", value.upper())


def _match_score(
    query: str,
    company_name: str,
    company_text: str,
    ticker_text: str,
) -> int | None:
    """Return a ranking score for a search match.

    Lower scores rank higher (sort ascending). The tier order favours the
    most specific identity first so a deep substring match never outranks a
    ticker/company that actually begins with the query:

    0. Exact ticker match.
    1. Exact company-name match.
    2. Ticker begins with the query.
    3. Company name begins with the query.
    4. A whole (non-ignored) word in the company name begins with the query.
    5. Company name contains the query.
    6. Ticker contains the query (only for queries of >= 4 characters).
    """

    # Exact ticker
    if query == ticker_text:
        return 0

    # Exact company name
    if query == company_text:
        return 1

    # Ticker starts with query (ranks above company-name prefix so a query
    # like "tata" surfaces TATACAP before "Tata ... Ltd" company prefixes).
    if ticker_text.startswith(query):
        return 2

    # Company starts with query
    if company_text.startswith(query):
        return 3

    # Any word starts with query
    for word in company_name.split():
        word = word.upper()
        if word in IGNORED_WORDS:
            continue
        if word.startswith(query):
            return 4

    # Company contains query
    if query in company_text:
        return 5

    # Only allow ticker substring matches if query is at least 4 characters
    if len(query) >= 4 and query in ticker_text:
        return 6

    return None
