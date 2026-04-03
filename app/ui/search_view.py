"""Search & Filter view — full-text search with filter bar and Excel export."""

from __future__ import annotations

import os
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QDate, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.database import DatabaseManager
from app.export import ExportManager
from app.models import Issue, IssueStatus, Priority
from app.ui.widgets.data_table import DataTable
from app.ui.widgets.status_badge import PriorityBadge, StatusBadge

# ── Column layout ───────────────────────────────────────────────────
_COLUMNS = [
    "ID", "Title", "Category", "Vendor",
    "Priority", "Status", "Reference No", "Cost", "Created", "Age",
]
_COL_ID    = 0
_COL_TITLE = 1
_COL_CAT   = 2
_COL_VEN   = 3
_COL_PRI   = 4
_COL_STA   = 5
_COL_REF   = 6
_COL_COST  = 7
_COL_DATE  = 8
_COL_AGE   = 9

_MONTHS = [
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]

_PRIORITIES = [
    ("Any Priority", None),
    ("Low",          "low"),
    ("Medium",       "medium"),
    ("High",         "high"),
    ("Urgent",       "urgent"),
]
_STATUSES = [
    ("Any Status",   None),
    ("Open",         "open"),
    ("In Progress",  "in_progress"),
    ("Waiting",      "waiting"),
    ("Resolved",     "resolved"),
    ("Cancelled",    "cancelled"),
]

_BTN_PRIMARY = """
    QPushButton {
        background-color: #5b8df6;
        color: #ffffff;
        border: none;
        border-radius: 7px;
        padding: 7px 18px;
        font-size: 13px;
        font-weight: 600;
    }
    QPushButton:hover   { background-color: #7aa3fa; }
    QPushButton:pressed { background-color: #3a6fd8; }
    QPushButton:disabled { background-color: #22222e; color: #52526e; }
"""
_BTN_GHOST = """
    QPushButton {
        background-color: transparent;
        color: #9494b0;
        border: 1px solid #3c3c52;
        border-radius: 7px;
        padding: 7px 14px;
        font-size: 12px;
    }
    QPushButton:hover { background-color: #22222e; color: #eeeef5; }
"""
_FILTER_COMBO = """
    QComboBox {
        background-color: #22222e;
        color: #eeeef5;
        border: 1px solid #2c2c3e;
        border-radius: 6px;
        padding: 5px 10px;
        min-height: 20px;
        font-size: 12px;
    }
    QComboBox:focus { border-color: #5b8df6; }
    QComboBox::drop-down { border: none; width: 20px; }
    QComboBox QAbstractItemView {
        background-color: #1c1c26;
        color: #eeeef5;
        border: 1px solid #3c3c52;
        selection-background-color: #5b8df6;
        outline: none;
    }
"""
_FILTER_DATE = """
    QDateEdit {
        background-color: #22222e;
        color: #eeeef5;
        border: 1px solid #2c2c3e;
        border-radius: 6px;
        padding: 5px 10px;
        min-height: 20px;
        font-size: 12px;
    }
    QDateEdit:focus { border-color: #5b8df6; }
    QDateEdit::drop-down { border: none; width: 20px; }
"""


def _friendly_date(iso: str) -> str:
    """Convert 'YYYY-MM-DD...' → 'Mar 30, 2026'."""
    try:
        y, m, d = iso[:10].split("-")
        return f"{_MONTHS[int(m)]} {int(d)}, {y}"
    except (ValueError, IndexError):
        return iso


class SearchView(QWidget):
    """Search & filter view with live results table and Excel export.

    Signals:
        open_issue_requested(int): Emitted with an issue_id on double-click.
        data_changed:              Emitted after any status/priority mutation.
    """

    open_issue_requested = Signal(int)
    data_changed         = Signal()

    def __init__(self, db: DatabaseManager, parent=None) -> None:
        super().__init__(parent)
        self._db            = db
        self._export_manager: ExportManager | None = None
        self._current_issues: list[Issue] = []
        self._category_map: dict[int, str] = {}
        self._vendor_map:   dict[int, str] = {}

        # Debounce timer so the search doesn't fire on every keypress
        self._search_timer = QTimer(self)
        self._search_timer.setInterval(250)
        self._search_timer.setSingleShot(True)
        self._search_timer.timeout.connect(self._run_search)

        self._build_ui()

    def set_export_manager(self, em: ExportManager) -> None:
        """Inject the export manager used to export resolved issues."""
        self._export_manager = em

    # ── Public API ──────────────────────────────────────────────────

    def refresh_combos(self) -> None:
        """Repopulate category and vendor combos from DB.

        Call this whenever the search page becomes visible so new vendors
        or categories added elsewhere are reflected here.
        """
        # Category combo
        current_cat = self._cat_combo.currentData()
        self._cat_combo.blockSignals(True)
        self._cat_combo.clear()
        self._cat_combo.addItem("Any Category", None)

        categories   = self._db.get_all_categories()
        parent_ids   = {c.parent_id for c in categories if c.parent_id is not None}
        name_map     = {c.id: c.name for c in categories}
        self._category_map = name_map

        for cat in categories:
            if cat.id in parent_ids:
                continue
            display = (
                f"{name_map[cat.parent_id]} \u203a {cat.name}"
                if cat.parent_id else cat.name
            )
            self._cat_combo.addItem(display, cat.id)

        idx = self._cat_combo.findData(current_cat)
        self._cat_combo.setCurrentIndex(max(idx, 0))
        self._cat_combo.blockSignals(False)

        # Vendor combo
        current_ven = self._ven_combo.currentData()
        self._ven_combo.blockSignals(True)
        self._ven_combo.clear()
        self._ven_combo.addItem("Any Vendor", None)

        vendors = self._db.get_all_vendors()
        self._vendor_map = {v.id: v.name for v in vendors}
        for v in vendors:
            self._ven_combo.addItem(v.name, v.id)

        idx = self._ven_combo.findData(current_ven)
        self._ven_combo.setCurrentIndex(max(idx, 0))
        self._ven_combo.blockSignals(False)

        self._run_search()

    # ── UI construction ─────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Page header ──────────────────────────────────────────
        header = QWidget()
        header.setFixedHeight(56)
        header.setStyleSheet(
            "background-color: #15151c; border-bottom: 1px solid #2c2c3e;"
        )
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(28, 0, 28, 0)
        h_layout.setSpacing(16)

        page_title = QLabel("Search & Filter")
        page_title.setStyleSheet("font-size: 18px; font-weight: 700; color: #eeeef5;")
        h_layout.addWidget(page_title)
        h_layout.addStretch()

        export_btn = QPushButton("Export to Excel")
        export_btn.setStyleSheet(_BTN_PRIMARY)
        export_btn.setFixedHeight(34)
        export_btn.clicked.connect(self._export_to_excel)
        h_layout.addWidget(export_btn)

        root.addWidget(header)

        # ── Filter bar ────────────────────────────────────────────
        filter_panel = QWidget()
        filter_panel.setStyleSheet("background-color: #15151c;")
        fp_layout = QVBoxLayout(filter_panel)
        fp_layout.setContentsMargins(28, 12, 28, 14)
        fp_layout.setSpacing(8)

        # Row 1: text search + category + status
        row1 = QHBoxLayout()
        row1.setSpacing(8)

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText(
            "\U0001f50d  Search title, description, serial number, reference, vendor, notes\u2026"
        )
        self._search_input.setFixedHeight(34)
        self._search_input.setStyleSheet("""
            QLineEdit {
                background-color: #15151c;
                color: #eeeef5;
                border: 1px solid #2c2c3e;
                border-radius: 7px;
                padding: 6px 12px;
                font-size: 13px;
            }
            QLineEdit:focus { border-color: #5b8df6; }
        """)
        self._search_input.textChanged.connect(self._search_timer.start)

        self._cat_combo = QComboBox()
        self._cat_combo.setFixedHeight(34)
        self._cat_combo.setMinimumWidth(160)
        self._cat_combo.setStyleSheet(_FILTER_COMBO)
        self._cat_combo.addItem("Any Category", None)
        self._cat_combo.currentIndexChanged.connect(self._run_search)

        self._sta_combo = QComboBox()
        self._sta_combo.setFixedHeight(34)
        self._sta_combo.setMinimumWidth(130)
        self._sta_combo.setStyleSheet(_FILTER_COMBO)
        for label, val in _STATUSES:
            self._sta_combo.addItem(label, val)
        self._sta_combo.currentIndexChanged.connect(self._run_search)

        row1.addWidget(self._search_input, 1)
        row1.addWidget(self._cat_combo)
        row1.addWidget(self._sta_combo)

        # Row 2: vendor + priority + dates + include resolved + clear
        row2 = QHBoxLayout()
        row2.setSpacing(8)

        self._ven_combo = QComboBox()
        self._ven_combo.setFixedHeight(34)
        self._ven_combo.setMinimumWidth(150)
        self._ven_combo.setStyleSheet(_FILTER_COMBO)
        self._ven_combo.addItem("Any Vendor", None)
        self._ven_combo.currentIndexChanged.connect(self._run_search)

        self._pri_combo = QComboBox()
        self._pri_combo.setFixedHeight(34)
        self._pri_combo.setMinimumWidth(125)
        self._pri_combo.setStyleSheet(_FILTER_COMBO)
        for label, val in _PRIORITIES:
            self._pri_combo.addItem(label, val)
        self._pri_combo.currentIndexChanged.connect(self._run_search)

        from_lbl = QLabel("From")
        from_lbl.setStyleSheet("color: #52526e; font-size: 11px;")

        self._date_from = QDateEdit()
        self._date_from.setCalendarPopup(True)
        self._date_from.setDisplayFormat("MMM d, yyyy")
        self._date_from.setFixedHeight(34)
        self._date_from.setFixedWidth(130)
        self._date_from.setStyleSheet(_FILTER_DATE)
        self._date_from.setSpecialValueText("\u2014")           # em-dash = "no filter"
        self._date_from.setDate(QDate(2000, 1, 1))             # sentinel = no filter
        self._date_from.setMinimumDate(QDate(2000, 1, 1))
        self._date_from.dateChanged.connect(self._run_search)

        to_lbl = QLabel("To")
        to_lbl.setStyleSheet("color: #52526e; font-size: 11px;")

        self._date_to = QDateEdit()
        self._date_to.setCalendarPopup(True)
        self._date_to.setDisplayFormat("MMM d, yyyy")
        self._date_to.setFixedHeight(34)
        self._date_to.setFixedWidth(130)
        self._date_to.setStyleSheet(_FILTER_DATE)
        self._date_to.setSpecialValueText("\u2014")
        self._date_to.setDate(QDate(2000, 1, 1))
        self._date_to.setMinimumDate(QDate(2000, 1, 1))
        self._date_to.dateChanged.connect(self._run_search)

        self._incl_resolved = QCheckBox("Include Resolved / Cancelled")
        self._incl_resolved.setStyleSheet("color: #9494b0; font-size: 12px;")
        self._incl_resolved.stateChanged.connect(self._run_search)

        clear_btn = QPushButton("Clear Filters")
        clear_btn.setStyleSheet(_BTN_GHOST)
        clear_btn.setFixedHeight(34)
        clear_btn.clicked.connect(self._clear_filters)

        row2.addWidget(self._ven_combo)
        row2.addWidget(self._pri_combo)
        row2.addSpacing(4)
        row2.addWidget(from_lbl)
        row2.addWidget(self._date_from)
        row2.addWidget(to_lbl)
        row2.addWidget(self._date_to)
        row2.addSpacing(4)
        row2.addWidget(self._incl_resolved)
        row2.addStretch()
        row2.addWidget(clear_btn)

        fp_layout.addLayout(row1)
        fp_layout.addLayout(row2)

        root.addWidget(filter_panel)

        # Separator
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("background-color: #2c2c3e; max-height: 1px; border: none;")
        root.addWidget(sep)

        # ── Results area ─────────────────────────────────────────
        results_area = QWidget()
        ra_layout = QVBoxLayout(results_area)
        ra_layout.setContentsMargins(28, 14, 28, 20)
        ra_layout.setSpacing(10)

        self._result_label = QLabel("0 results")
        self._result_label.setStyleSheet("color: #52526e; font-size: 12px;")
        ra_layout.addWidget(self._result_label)

        # Table
        self._table = DataTable(_COLUMNS)
        self._table.setColumnWidth(_COL_ID,    44)
        self._table.setColumnWidth(_COL_TITLE, 220)
        self._table.setColumnWidth(_COL_CAT,   130)
        self._table.setColumnWidth(_COL_VEN,   120)
        self._table.setColumnWidth(_COL_PRI,   82)
        self._table.setColumnWidth(_COL_STA,   104)
        self._table.setColumnWidth(_COL_REF,   110)
        self._table.setColumnWidth(_COL_COST,  90)
        self._table.setColumnWidth(_COL_DATE,  110)
        # _COL_AGE stretches

        self._table.doubleClicked.connect(self._on_double_click)
        self._table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._table.customContextMenuRequested.connect(self._show_context_menu)

        ra_layout.addWidget(self._table)
        root.addWidget(results_area)

    # ── Search logic ────────────────────────────────────────────────

    def _run_search(self) -> None:
        """Execute the current search/filter combination and populate the table."""
        # Collect filter values
        search_text = self._search_input.text().strip() or None
        cat_id      = self._cat_combo.currentData()
        sta_val     = self._sta_combo.currentData()
        ven_id      = self._ven_combo.currentData()
        pri_val     = self._pri_combo.currentData()

        # Dates — QDate(2000,1,1) is our sentinel for "not set"
        _sentinel = QDate(2000, 1, 1)
        date_from = (
            self._date_from.date().toString("yyyy-MM-dd")
            if self._date_from.date() != _sentinel else None
        )
        date_to = (
            self._date_to.date().toString("yyyy-MM-dd") + " 23:59:59"
            if self._date_to.date() != _sentinel else None
        )

        status = IssueStatus(sta_val) if sta_val else None
        priority = Priority(pri_val) if pri_val else None

        issues = self._db.get_all_issues(
            status      = status,
            category_id = cat_id,
            vendor_id   = ven_id,
            priority    = priority,
            date_from   = date_from,
            date_to     = date_to,
            search      = search_text,
        )

        # Apply include-resolved filter client-side (simpler than extra DB param)
        if not self._incl_resolved.isChecked() and status is None:
            issues = [
                i for i in issues
                if i.status not in (IssueStatus.RESOLVED, IssueStatus.CANCELLED)
            ]

        self._current_issues = issues
        self._populate_table(issues)

    def _populate_table(self, issues: list[Issue]) -> None:
        """Fill the results table with the given issues."""
        count = len(issues)
        noun  = "result" if count == 1 else "results"
        self._result_label.setText(f"{count} {noun}")

        self._table.set_row_count_silent(count)
        today = datetime.now(tz=timezone.utc).date()
        _pri_order = {"urgent": 0, "high": 1, "medium": 2, "low": 3}

        for row, issue in enumerate(issues):
            # ID
            id_item = QTableWidgetItem()
            id_item.setData(Qt.ItemDataRole.DisplayRole, issue.id)
            self._table.setItem(row, _COL_ID, id_item)

            # Title
            self._table.setItem(row, _COL_TITLE, QTableWidgetItem(issue.title))

            # Category
            cat = self._category_map.get(issue.category_id)
            if cat is None:
                cat_obj = self._db.get_category_by_id(issue.category_id)
                cat = cat_obj.name if cat_obj else "—"
            self._table.setItem(row, _COL_CAT, QTableWidgetItem(cat))

            # Vendor
            ven = self._vendor_map.get(issue.vendor_id, "—") if issue.vendor_id else "—"
            self._table.setItem(row, _COL_VEN, QTableWidgetItem(ven))

            # Priority badge + sortable item
            p_item = QTableWidgetItem()
            p_item.setData(Qt.ItemDataRole.UserRole, _pri_order.get(issue.priority.value, 9))
            self._table.setItem(row, _COL_PRI, p_item)
            self._table.setCellWidget(row, _COL_PRI, PriorityBadge(issue.priority.value))

            # Status badge
            s_item = QTableWidgetItem(issue.status.value)
            self._table.setItem(row, _COL_STA, s_item)
            self._table.setCellWidget(row, _COL_STA, StatusBadge(issue.status.value))

            # Reference No
            self._table.setItem(row, _COL_REF, QTableWidgetItem(issue.reference_no or ""))

            # Cost
            cost_str = (
                f"{issue.currency} {issue.cost:,.2f}" if issue.cost else ""
            )
            cost_item = QTableWidgetItem()
            cost_item.setData(Qt.ItemDataRole.UserRole, issue.cost or 0.0)
            cost_item.setText(cost_str)
            self._table.setItem(row, _COL_COST, cost_item)

            # Created date
            created_str = _friendly_date(issue.created_at[:10]) if issue.created_at else "—"
            self._table.setItem(row, _COL_DATE, QTableWidgetItem(created_str))

            # Age in days
            try:
                age = (today - datetime.fromisoformat(issue.created_at).date()).days
            except (ValueError, TypeError):
                age = 0
            age_item = QTableWidgetItem()
            age_item.setData(Qt.ItemDataRole.DisplayRole, age)
            self._table.setItem(row, _COL_AGE, age_item)

        self._table.done_inserting()

    def _clear_filters(self) -> None:
        """Reset all filters to their defaults and re-run the search."""
        self._search_timer.stop()
        self._search_input.clear()
        self._cat_combo.setCurrentIndex(0)
        self._sta_combo.setCurrentIndex(0)
        self._ven_combo.setCurrentIndex(0)
        self._pri_combo.setCurrentIndex(0)
        _sentinel = QDate(2000, 1, 1)
        self._date_from.setDate(_sentinel)
        self._date_to.setDate(_sentinel)
        self._incl_resolved.setChecked(False)
        self._run_search()

    # ── Interaction handlers ────────────────────────────────────────

    def _on_double_click(self, index) -> None:
        """Emit open_issue_requested for the clicked row."""
        id_item = self._table.item(index.row(), _COL_ID)
        if id_item:
            self.open_issue_requested.emit(
                id_item.data(Qt.ItemDataRole.DisplayRole)
            )

    def _show_context_menu(self, pos) -> None:
        """Right-click context menu — same actions as the dashboard."""
        row = self._table.rowAt(pos.y())
        if row < 0:
            return
        id_item = self._table.item(row, _COL_ID)
        if not id_item:
            return
        issue_id = id_item.data(Qt.ItemDataRole.DisplayRole)

        menu = QMenu(self)

        act_progress  = QAction("Mark In Progress", self)
        act_waiting   = QAction("Mark Waiting",     self)
        act_resolved  = QAction("Mark Resolved",    self)
        act_cancelled = QAction("Mark Cancelled",   self)
        menu.addAction(act_progress)
        menu.addAction(act_waiting)
        menu.addAction(act_resolved)
        menu.addAction(act_cancelled)
        menu.addSeparator()

        priority_menu = menu.addMenu("Change Priority")
        for p in ("urgent", "high", "medium", "low"):
            act = QAction(p.title(), priority_menu)
            act.setData(p)
            priority_menu.addAction(act)

        act_progress.triggered.connect(
            lambda: self._set_status(issue_id, IssueStatus.IN_PROGRESS)
        )
        act_waiting.triggered.connect(
            lambda: self._set_status(issue_id, IssueStatus.WAITING)
        )
        act_resolved.triggered.connect(
            lambda: self._set_status(issue_id, IssueStatus.RESOLVED)
        )
        act_cancelled.triggered.connect(
            lambda: self._set_status(issue_id, IssueStatus.CANCELLED)
        )
        priority_menu.triggered.connect(
            lambda action: self._set_priority(issue_id, action.data())
        )

        menu.exec(self._table.viewport().mapToGlobal(pos))

    def _set_status(self, issue_id: int, status: IssueStatus) -> None:
        """Update status, refresh table, and notify main window."""
        extra = {}
        if status == IssueStatus.RESOLVED:
            extra["resolved_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._db.update_issue(issue_id, status=status, **extra)
        self._run_search()
        self.data_changed.emit()
        if status == IssueStatus.RESOLVED:
            self._maybe_export(issue_id)

    def _maybe_export(self, issue_id: int) -> None:
        """Prompt the user to export a resolved issue to Excel."""
        if self._export_manager is None:
            return
        reply = QMessageBox.question(
            self,
            "Export to Excel?",
            f"Issue #{issue_id} has been resolved.\n\nExport it to the Excel tracker now?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        success, message = self._export_manager.export_issue(issue_id)
        if success:
            reply2 = QMessageBox.information(
                self,
                "Exported",
                f"Issue #{issue_id} exported successfully.\n\n{message}\n\nOpen the file now?",
                QMessageBox.StandardButton.Open | QMessageBox.StandardButton.Ok,
                QMessageBox.StandardButton.Open,
            )
            if reply2 == QMessageBox.StandardButton.Open:
                try:
                    os.startfile(message)
                except Exception:
                    pass
        else:
            QMessageBox.warning(
                self,
                "Export Failed",
                f"Could not export issue #{issue_id}:\n\n{message}",
            )

    def _set_priority(self, issue_id: int, priority_str: str) -> None:
        """Update priority, refresh table, and notify main window."""
        self._db.update_issue(issue_id, priority=Priority(priority_str))
        self._run_search()
        self.data_changed.emit()

    # ── Excel export ────────────────────────────────────────────────

    def _export_to_excel(self) -> None:
        """Export current search results to a user-chosen Excel file."""
        if not self._current_issues:
            QMessageBox.information(
                self, "Nothing to Export", "No issues match the current filters."
            )
            return

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export to Excel",
            f"IT_Issues_Export_{date.today().strftime('%Y%m%d')}.xlsx",
            "Excel Files (*.xlsx)",
        )
        if not path:
            return

        try:
            self._write_excel(Path(path))
            QMessageBox.information(
                self,
                "Export Complete",
                f"Exported {len(self._current_issues)} issue(s) to:\n{path}",
            )
        except Exception as exc:
            QMessageBox.critical(
                self, "Export Failed", f"Could not write Excel file:\n{exc}"
            )

    def _write_excel(self, dest: Path) -> None:
        """Write the current issue list to an Excel workbook.

        Args:
            dest: Absolute path for the output ``.xlsx`` file.
        """
        import openpyxl
        from openpyxl.styles import Alignment, Font, PatternFill

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Issues"

        # ── Header ────────────────────────────────────────────────
        headers = [
            "ID", "Title", "Category", "Vendor", "Priority", "Status",
            "Device Model", "Serial Number", "Asset Tag",
            "Cost", "Currency", "Reference No", "Assigned To",
            "Created", "Updated", "Resolved",
            "Notes", "Line Items",
        ]

        header_font = Font(bold=True, color="F5F5F7", size=11)
        header_fill = PatternFill("solid", fgColor="1C1C1E")
        center_al   = Alignment(horizontal="center", vertical="center")

        for col_idx, h in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col_idx, value=h)
            cell.font      = header_font
            cell.fill      = header_fill
            cell.alignment = center_al

        ws.freeze_panes = "A2"

        # ── Column widths ─────────────────────────────────────────
        col_widths = [6, 40, 20, 20, 12, 14, 20, 18, 14,
                      12, 10, 18, 20, 18, 18, 18, 40, 40]
        for i, w in enumerate(col_widths, start=1):
            ws.column_dimensions[
                openpyxl.utils.get_column_letter(i)
            ].width = w

        # Pre-build lookup maps (they may be empty on first visit)
        cat_map = {c.id: c.name for c in self._db.get_all_categories()}
        ven_map = {v.id: v.name for v in self._db.get_all_vendors()}

        # ── Data rows ─────────────────────────────────────────────
        wrap = Alignment(wrap_text=True, vertical="top")

        for row_idx, issue in enumerate(self._current_issues, start=2):
            # Notes: concatenate all notes for this issue
            notes_text = "\n".join(
                f"[{n.created_at}] {n.note}"
                for n in self._db.get_notes_for_issue(issue.id)
            )

            # Line items: one line per item
            line_items_text = "\n".join(
                f"{li.item_name} x{li.quantity} @ {li.unit_cost:.2f}"
                + (f" — {li.note}" if li.note else "")
                for li in self._db.get_line_items_for_issue(issue.id)
            )

            row_data = [
                issue.id,
                issue.title,
                cat_map.get(issue.category_id, ""),
                ven_map.get(issue.vendor_id, "") if issue.vendor_id else "",
                issue.priority.value,
                issue.status.value,
                issue.device_model   or "",
                issue.serial_number  or "",
                issue.asset_tag      or "",
                issue.cost           or "",
                issue.currency,
                issue.reference_no   or "",
                issue.assigned_to    or "",
                issue.created_at[:10]  if issue.created_at  else "",
                issue.updated_at[:10]  if issue.updated_at  else "",
                issue.resolved_at[:10] if issue.resolved_at else "",
                notes_text,
                line_items_text,
            ]

            for col_idx, value in enumerate(row_data, start=1):
                cell = ws.cell(row=row_idx, column=col_idx, value=value)
                if col_idx in (17, 18):   # Notes, Line Items
                    cell.alignment = wrap

        ws.auto_filter.ref = f"A1:{openpyxl.utils.get_column_letter(len(headers))}1"

        wb.save(str(dest))
