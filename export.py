"""Excel export helpers for StockSense."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill, Side, Border
from openpyxl.utils import get_column_letter

from core.metadata import APP_VERSION
from api.news import NewsArticle
from utils.paths import reports_dir
from api.stock import StockInfo
from utils.utils import timestamp_for_filename


REPORTS_DIR = reports_dir()
BRAND_FILL = PatternFill("solid", fgColor="0B1F2A")
HEADER_FILL = PatternFill("solid", fgColor="00A884")
SUBTLE_FILL = PatternFill("solid", fgColor="EAF7F4")
WHITE_FONT = Font(color="FFFFFF", bold=True)
TITLE_FONT = Font(color="FFFFFF", bold=True, size=16)
BODY_FONT = Font(color="1F2933")
LINK_FONT = Font(color="0563C1", underline="single")
THIN_BORDER = Border(
    left=Side(style="thin", color="D9E2EC"),
    right=Side(style="thin", color="D9E2EC"),
    top=Side(style="thin", color="D9E2EC"),
    bottom=Side(style="thin", color="D9E2EC"),
)


def export_result_to_excel(
    stock: StockInfo,
    articles: list[NewsArticle],
    export_dir: str | Path = REPORTS_DIR,
) -> Path:
    """Export stock information and news articles to an Excel workbook."""
    directory = Path(export_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"StockSense_{timestamp_for_filename()}.xlsx"

    stock_rows = [
        {"Field": _labelize(key), "Value": value if value is not None else "N/A"}
        for key, value in stock.to_dict().items()
    ]
    news_rows = [
        {
            "Published Time": article.published_time,
            "Source": article.source,
            "Headline": article.headline,
            "URL": article.url,
        }
        for article in articles
    ] or [
        {
            "Published Time": "No recent news found.",
            "Source": "",
            "Headline": "",
            "URL": "",
        }
    ]

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        pd.DataFrame(stock_rows).to_excel(
            writer,
            sheet_name="Stock Information",
            startrow=3,
            index=False,
        )
        pd.DataFrame(news_rows).to_excel(
            writer,
            sheet_name="News",
            startrow=3,
            index=False,
        )
        _style_stock_sheet(writer, stock.company_name)
        _style_news_sheet(writer)

    return path


def _labelize(value: str) -> str:
    """Convert snake_case keys into readable labels."""
    return value.replace("_", " ").title()


def _style_stock_sheet(writer: pd.ExcelWriter, company_name: str) -> None:
    """Apply report styling to the stock information sheet."""
    worksheet = writer.book["Stock Information"]
    worksheet.sheet_view.showGridLines = False
    worksheet.freeze_panes = "A5"
    worksheet.merge_cells("A1:B1")
    worksheet["A1"] = f"StockSense {APP_VERSION} Stock Report"
    worksheet["A1"].fill = BRAND_FILL
    worksheet["A1"].font = TITLE_FONT
    worksheet["A1"].alignment = Alignment(horizontal="center")
    worksheet["A2"] = "Company"
    worksheet["B2"] = company_name
    worksheet["A2"].font = Font(bold=True, color="00A884")
    worksheet["B2"].font = Font(bold=True, color="1F2933")

    _style_header_row(worksheet, 4, 2)
    _style_table_body(worksheet, start_row=5, max_col=2)
    _set_column_widths(worksheet, {"A": 28, "B": 34})


def _style_news_sheet(writer: pd.ExcelWriter) -> None:
    """Apply report styling to the news sheet."""
    worksheet = writer.book["News"]
    worksheet.sheet_view.showGridLines = False
    worksheet.freeze_panes = "A5"
    worksheet.merge_cells("A1:D1")
    worksheet["A1"] = f"StockSense {APP_VERSION} News Report"
    worksheet["A1"].fill = BRAND_FILL
    worksheet["A1"].font = TITLE_FONT
    worksheet["A1"].alignment = Alignment(horizontal="center")

    _style_header_row(worksheet, 4, 4)
    _style_table_body(worksheet, start_row=5, max_col=4)
    _set_column_widths(
        worksheet,
        {
            "A": 24,
            "B": 22,
            "C": 60,
            "D": 55,
        },
    )

    for row in range(5, worksheet.max_row + 1):
        url_cell = worksheet[f"D{row}"]
        if url_cell.value:
            url_cell.hyperlink = str(url_cell.value)
            url_cell.font = LINK_FONT


def _style_header_row(worksheet: object, row: int, max_col: int) -> None:
    """Style table headers."""
    for col in range(1, max_col + 1):
        cell = worksheet.cell(row=row, column=col)
        cell.fill = HEADER_FILL
        cell.font = WHITE_FONT
        cell.border = THIN_BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center")
    worksheet.row_dimensions[row].height = 24


def _style_table_body(worksheet: object, start_row: int, max_col: int) -> None:
    """Style report table body cells."""
    for row in range(start_row, worksheet.max_row + 1):
        for col in range(1, max_col + 1):
            cell = worksheet.cell(row=row, column=col)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if row % 2 == 0:
                cell.fill = SUBTLE_FILL
    for row in range(start_row, worksheet.max_row + 1):
        worksheet.row_dimensions[row].height = 30


def _set_column_widths(worksheet: object, widths: dict[str, int]) -> None:
    """Set readable column widths."""
    for column, width in widths.items():
        worksheet.column_dimensions[column].width = width

    for column_index in range(1, worksheet.max_column + 1):
        column_letter = get_column_letter(column_index)
        worksheet.column_dimensions[column_letter].bestFit = True
