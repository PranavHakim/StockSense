"""News & AI Brief View - News intelligence and AI summaries."""

from __future__ import annotations

import webbrowser
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QGroupBox,
    QMessageBox,
    QAbstractItemView,
    QDialog,
    QVBoxLayout as QVBoxLayout2,
    QTextEdit,
    QDialogButtonBox,
    QSplitter,
)

from core.app_service import StockSenseService
from gui.workers import ServiceWorker


class NewsView(QWidget):
    """News & AI Brief view."""

    def __init__(self, service: StockSenseService, thread_pool):
        super().__init__()
        self.service = service
        self.thread_pool = thread_pool
        self._current_articles = []
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        # Header
        header_layout = QHBoxLayout()
        title = QLabel("News & AI Brief")
        title.setProperty("heading", True)
        header_layout.addWidget(title)
        header_layout.addStretch()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search news for company/ticker (e.g., RELIANCE, TCS)...")
        self.search_input.setMinimumWidth(300)
        self.search_input.returnPressed.connect(self._fetch_news)
        header_layout.addWidget(self.search_input)

        self.fetch_btn = QPushButton("Fetch News")
        self.fetch_btn.setProperty("primary", True)
        self.fetch_btn.clicked.connect(self._fetch_news)
        header_layout.addWidget(self.fetch_btn)

        layout.addLayout(header_layout)

        # Main content splitter
        splitter = QSplitter(Qt.Orientation.Vertical)
        layout.addWidget(splitter, 1)

        # News table
        news_group = QGroupBox("Latest News")
        news_layout = QVBoxLayout(news_group)

        self.news_table = self._create_table([
            "Headline", "Source", "Published", "Sentiment", "Category", "Relevance"
        ])
        self.news_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.news_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.news_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.news_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.news_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.news_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.news_table.doubleClicked.connect(self._open_selected_article)
        news_layout.addWidget(self.news_table)

        splitter.addWidget(news_group)

        # AI Brief section
        ai_group = QGroupBox("AI Brief")
        ai_layout = QVBoxLayout(ai_group)

        ai_header = QHBoxLayout()
        ai_title = QLabel("AI-Generated Summary")
        ai_title.setProperty("subheading", True)
        ai_header.addWidget(ai_title)
        ai_header.addStretch()

        self.ai_brief_btn = QPushButton("Generate AI Brief")
        self.ai_brief_btn.setProperty("primary", True)
        self.ai_brief_btn.clicked.connect(self._generate_ai_brief)
        ai_header.addWidget(self.ai_brief_btn)
        ai_layout.addLayout(ai_header)

        self.ai_brief_text = QTextEdit()
        self.ai_brief_text.setReadOnly(True)
        self.ai_brief_text.setPlaceholderText("Click 'Generate AI Brief' to create an AI summary of the news above...")
        self.ai_brief_text.setMinimumHeight(200)
        ai_layout.addWidget(self.ai_brief_text)

        splitter.addWidget(ai_group)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 1)

        # Check AI availability and update button state
        self._update_ai_button_state()

    def _create_table(self, headers: list[str]) -> QTableWidget:
        """Create a configured table widget."""
        table = QTableWidget()
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.horizontalHeader().setStretchLastSection(True)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        table.verticalHeader().setVisible(False)
        table.setShowGrid(False)
        return table

    def _fetch_news(self) -> None:
        """Fetch news for the searched stock."""
        query = self.search_input.text().strip()
        if not query:
            QMessageBox.information(self, "Search Required", "Please enter a company name or ticker to search for news.")
            return

        self.fetch_btn.setEnabled(False)
        self.fetch_btn.setText("Fetching...")

        # Use enhanced news intelligence
        worker = ServiceWorker(
            self.service.get_stock_news,
            query,  # stock_name
            None,   # ticker (optional)
            15,     # count
            True,   # enhanced
        )
        worker.signals.finished.connect(self._on_news_loaded)
        worker.signals.error.connect(self._on_news_error)
        self.thread_pool.start(worker)

    def _on_news_loaded(self, articles: list) -> None:
        """Handle loaded news articles."""
        self.fetch_btn.setEnabled(True)
        self.fetch_btn.setText("Fetch News")
        self._current_articles = articles

        self.news_table.setRowCount(0)
        for article in articles:
            row = self.news_table.rowCount()
            self.news_table.insertRow(row)

            self.news_table.setItem(row, 0, QTableWidgetItem(getattr(article, "title", getattr(getattr(article, "article", None), "title", getattr(article, "headline", "")))))

            source = getattr(article, 'source', 'Unknown')
            self.news_table.setItem(row, 1, QTableWidgetItem(source))

            published = getattr(article, 'published_at', None)
            if published:
                self.news_table.setItem(row, 2, QTableWidgetItem(str(published)[:19].replace('T', ' ')))
            else:
                self.news_table.setItem(row, 2, QTableWidgetItem("—"))

            # Sentiment with color coding
            sentiment = getattr(article, 'sentiment', None)
            sentiment_item = QTableWidgetItem(str(sentiment) if sentiment else "—")
            if sentiment:
                if 'positive' in str(sentiment).lower():
                    sentiment_item.setForeground(Qt.GlobalColor.green)
                elif 'negative' in str(sentiment).lower():
                    sentiment_item.setForeground(Qt.GlobalColor.red)
                else:
                    sentiment_item.setForeground(Qt.GlobalColor.gray)
            self.news_table.setItem(row, 3, sentiment_item)

            category = getattr(article, 'category', None)
            self.news_table.setItem(row, 4, QTableWidgetItem(str(category) if category else "—"))

            relevance = getattr(article, 'relevance_score', None)
            rel_item = QTableWidgetItem(f"{relevance:.2f}" if relevance else "—")
            if relevance and relevance > 0.7:
                rel_item.setForeground(Qt.GlobalColor.green)
            elif relevance and relevance > 0.4:
                rel_item.setForeground(Qt.GlobalColor.gray)
            else:
                rel_item.setForeground(Qt.GlobalColor.red)
            self.news_table.setItem(row, 5, rel_item)

        self._update_ai_button_state()

    def _on_news_error(self, error: str) -> None:
        """Handle news load error."""
        self.fetch_btn.setEnabled(True)
        self.fetch_btn.setText("Fetch News")
        QMessageBox.warning(self, "News Error", f"Failed to fetch news:\n{error}")

    def _update_ai_button_state(self) -> None:
        """Update AI brief button based on availability and articles."""
        has_articles = len(self._current_articles) > 0
        ai_configured = self.service.is_ai_configured()

        self.ai_brief_btn.setEnabled(has_articles and ai_configured)

        if not ai_configured:
            self.ai_brief_btn.setToolTip("AI not configured. Set STOCKSENSE_AI_ENABLED=true and provide API key in settings.")
        elif not has_articles:
            self.ai_brief_btn.setToolTip("Fetch news first to generate AI brief.")
        else:
            self.ai_brief_btn.setToolTip("Generate AI summary of current news articles.")

    def _generate_ai_brief(self) -> None:
        """Generate AI news summary."""
        if not self._current_articles:
            return

        # Get stock name from search input or first article
        stock_name = self.search_input.text().strip()
        if not stock_name and self._current_articles:
            # Try to extract from first article
            stock_name = getattr(self._current_articles[0], 'source', 'Stock')

        self.ai_brief_btn.setEnabled(False)
        self.ai_brief_btn.setText("Generating...")
        self.ai_brief_text.setPlainText("Generating AI brief...")

        worker = ServiceWorker(
            self.service.generate_ai_news_summary,
            stock_name,
            self._current_articles,
        )
        worker.signals.finished.connect(self._on_ai_brief_generated)
        worker.signals.error.connect(self._on_ai_brief_error)
        self.thread_pool.start(worker)

    def _on_ai_brief_generated(self, summary) -> None:
        """Handle generated AI brief."""
        self.ai_brief_btn.setEnabled(True)
        self.ai_brief_btn.setText("Generate AI Brief")

        if summary is None:
            self.ai_brief_text.setPlainText("AI brief generation failed. Check if AI is properly configured.")
            return

        # Format the summary
        text = f"<h3>AI News Summary for {summary.stock_name}</h3>"
        text += f"<p><b>Generated:</b> {summary.generated_at.strftime('%Y-%m-%d %H:%M')}</p>"
        text += f"<p><b>Articles Analyzed:</b> {summary.article_count}</p>"
        text += "<hr>"
        text += f"<p>{summary.summary}</p>"

        if summary.key_themes:
            text += "<p><b>Key Themes:</b></p><ul>"
            for theme in summary.key_themes:
                text += f"<li>{theme}</li>"
            text += "</ul>"

        if summary.sentiment_distribution:
            text += "<p><b>Sentiment Distribution:</b></p><ul>"
            for sent, count in summary.sentiment_distribution.items():
                text += f"<li>{sent}: {count}</li>"
            text += "</ul>"

        self.ai_brief_text.setHtml(text)

    def _on_ai_brief_error(self, error: str) -> None:
        """Handle AI brief generation error."""
        self.ai_brief_btn.setEnabled(True)
        self.ai_brief_btn.setText("Generate AI Brief")
        self.ai_brief_text.setPlainText(f"Error generating AI brief:\n{error}")

    def _open_selected_article(self) -> None:
        """Open selected article in browser."""
        row = self.news_table.currentRow()
        if row < 0 or row >= len(self._current_articles):
            return

        article = self._current_articles[row]
        url = getattr(article, 'url', None)
        if url:
            webbrowser.open(url)
        else:
            QMessageBox.information(self, "No URL", "This article does not have a URL to open.")