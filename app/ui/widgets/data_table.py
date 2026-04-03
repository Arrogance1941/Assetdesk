"""Styled QTableWidget base used across the application."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget


class DataTable(QTableWidget):
    """QTableWidget preconfigured with the app's dark style.

    Features:
    - Alternating row colours
    - Full-row selection (single row at a time)
    - Non-editable cells
    - Last column stretches to fill available width
    - Hover highlight
    - Horizontal header click-to-sort
    """

    def __init__(self, columns: list[str], parent=None) -> None:
        super().__init__(0, len(columns), parent)
        self.setHorizontalHeaderLabels(columns)
        self._configure()

    def _configure(self) -> None:
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setSortingEnabled(True)
        self.setShowGrid(False)
        self.setMouseTracking(True)
        self.verticalHeader().setVisible(False)

        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        header.setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )

        self.verticalHeader().setDefaultSectionSize(36)

        self.setStyleSheet("""
            QTableWidget {
                background-color: #15151c;
                alternate-background-color: #13131a;
                color: #eeeef5;
                border: none;
                gridline-color: transparent;
                font-size: 13px;
            }
            QTableWidget::item {
                padding: 5px 10px;
                border: none;
            }
            QTableWidget::item:selected {
                background-color: #1e2d52;
                color: #eeeef5;
            }
            QTableWidget::item:hover {
                background-color: #1c1c26;
            }
            QHeaderView::section {
                background-color: #15151c;
                color: #52526e;
                padding: 7px 10px;
                border: none;
                border-bottom: 1px solid #2c2c3e;
                font-size: 10px;
                font-weight: 700;
                letter-spacing: 0.8px;
                text-transform: uppercase;
            }
            QHeaderView::section:hover {
                color: #9494b0;
            }
            QScrollBar:vertical {
                background: transparent;
                width: 8px;
            }
            QScrollBar::handle:vertical {
                background: #2c2c3e;
                border-radius: 4px;
                min-height: 24px;
            }
            QScrollBar::handle:vertical:hover { background: #3c3c52; }
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical { height: 0; }
        """)

    def set_row_count_silent(self, count: int) -> None:
        """Set row count without triggering sort — call before bulk inserts."""
        self.setSortingEnabled(False)
        self.setRowCount(count)

    def done_inserting(self) -> None:
        """Re-enable sorting after a bulk insert."""
        self.setSortingEnabled(True)
