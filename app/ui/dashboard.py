"""Dashboard view — summary cards + active issues table."""

from __future__ import annotations

import os
from datetime import datetime, timezone

from PySide6.QtCore import Qt, QPoint, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.database import DatabaseManager
from app.export import ExportManager
from app.models import IssueStatus, Priority
from app.ui.widgets.data_table import DataTable
from app.ui.widgets.status_badge import PriorityBadge, StatusBadge

# ── Column configuration ────────────────────────────────────────────
_COLUMNS  = ["ID", "Title", "Category", "Vendor", "Priority", "Status", "Created", "Age"]
_COL_ID       = 0
_COL_TITLE    = 1
_COL_CATEGORY = 2
_COL_VENDOR   = 3
_COL_PRIORITY = 4
_COL_STATUS   = 5
_COL_CREATED  = 6
_COL_AGE      = 7

# Card accent dots
_CARD_DOTS = {
    "open":        "#5b8df6",
    "in_progress": "#f5a623",
    "waiting":     "#f0cc10",
    "resolved":    "#11d97e",
    "today":       "#9f6ef5",
}

_MONTHS = [
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


def _friendly_date(iso_date: str) -> str:
    """Convert 'YYYY-MM-DD' to 'Mar 27, 2026'."""
    try:
        y, m, d = iso_date[:10].split("-")
        return f"{_MONTHS[int(m)]} {int(d)}, {y}"
    except (ValueError, IndexError):
        return iso_date


class _StatCard(QFrame):
    """Flat summary card with a coloured dot indicator, large count, and label."""

    def __init__(self, label: str, dot_color: str, parent=None) -> None:
        super().__init__(parent)

        dot = QLabel("●")
        dot.setStyleSheet(f"color: {dot_color}; font-size: 10px;")
        dot.setFixedWidth(14)

        label_lbl = QLabel(label)
        label_lbl.setObjectName("cardLabel")

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(4)
        top_row.addWidget(dot)
        top_row.addWidget(label_lbl)
        top_row.addStretch()

        self._count_label = QLabel("0")
        self._count_label.setObjectName("cardCount")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)
        layout.addLayout(top_row)
        layout.addWidget(self._count_label)

        self.setFixedHeight(96)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet("""
            _StatCard {
                background-color: #222232;
                border-radius: 10px;
                border: 1px solid #2c2c3e;
            }
            QLabel#cardCount {
                color: #eeeef5;
                font-size: 32px;
                font-weight: 700;
            }
            QLabel#cardLabel {
                color: #9494b0;
                font-size: 12px;
            }
        """)

    def set_count(self, count: int) -> None:
        """Update the numeric value displayed on the card."""
        self._count_label.setText(str(count))


class DashboardView(QWidget):
    """Main dashboard showing KPI cards and the active-issues table."""

    open_issue_requested = Signal(int)  # emitted with issue_id on double-click
    data_changed         = Signal()     # emitted after any status/priority mutation

    def __init__(self, db: DatabaseManager, parent=None) -> None:
        super().__init__(parent)
        self._db = db
        self._export_manager: ExportManager | None = None
        self._category_map: dict[int, str] = {}
        self._vendor_map: dict[int, str] = {}
        self._build_ui()
        self.refresh()

    def set_export_manager(self, em: ExportManager) -> None:
        """Inject the export manager used to export resolved issues."""
        self._export_manager = em

    # ── UI construction ─────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(20)

        # Page title
        title = QLabel("Dashboard")
        title.setStyleSheet(
            "font-size: 22px; font-weight: 700; color: #eeeef5;"
        )
        root.addWidget(title)

        # Summary cards
        cards_row = QHBoxLayout()
        cards_row.setSpacing(12)

        self._card_open     = _StatCard("Open",                _CARD_DOTS["open"])
        self._card_progress = _StatCard("In Progress",         _CARD_DOTS["in_progress"])
        self._card_waiting  = _StatCard("Waiting",             _CARD_DOTS["waiting"])
        self._card_resolved = _StatCard("Resolved This Month", _CARD_DOTS["resolved"])
        self._card_today    = _StatCard("Created Today",       _CARD_DOTS["today"])

        for card in (
            self._card_open, self._card_progress, self._card_waiting,
            self._card_resolved, self._card_today,
        ):
            cards_row.addWidget(card)

        root.addLayout(cards_row)

        # Section label
        table_label = QLabel("Active Issues")
        table_label.setStyleSheet(
            "font-size: 13px; font-weight: 600; color: #9494b0;"
            " letter-spacing: 0.3px;"
        )
        root.addWidget(table_label)

        # Issues table
        self._table = DataTable(_COLUMNS)
        self._table.setColumnWidth(_COL_ID,       44)
        self._table.setColumnWidth(_COL_TITLE,    260)
        self._table.setColumnWidth(_COL_CATEGORY, 145)
        self._table.setColumnWidth(_COL_VENDOR,   130)
        self._table.setColumnWidth(_COL_PRIORITY, 82)
        self._table.setColumnWidth(_COL_STATUS,   100)
        self._table.setColumnWidth(_COL_CREATED,  120)
        # Age stretches

        self._table.doubleClicked.connect(self._on_double_click)
        self._table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._table.customContextMenuRequested.connect(self._show_context_menu)

        root.addWidget(self._table)

    # ── Data loading ────────────────────────────────────────────────

    def refresh(self) -> None:
        """Reload all data from the database and repaint the view."""
        self._category_map = {c.id: c.name for c in self._db.get_all_categories()}
        self._vendor_map   = {v.id: v.name for v in self._db.get_all_vendors()}

        counts = self._db.count_by_status()
        self._card_open.set_count(counts.get("open", 0))
        self._card_progress.set_count(counts.get("in_progress", 0))
        self._card_waiting.set_count(counts.get("waiting", 0))
        self._card_resolved.set_count(self._db.count_resolved_this_month())
        self._card_today.set_count(self._db.count_created_today())

        issues = [
            i for i in self._db.get_all_issues()
            if i.status not in (IssueStatus.RESOLVED, IssueStatus.CANCELLED)
        ]

        self._table.set_row_count_silent(len(issues))

        today = datetime.now(tz=timezone.utc).date()
        _priority_order = {"urgent": 0, "high": 1, "medium": 2, "low": 3}

        for row, issue in enumerate(issues):
            # ID
            id_item = QTableWidgetItem()
            id_item.setData(Qt.ItemDataRole.DisplayRole, issue.id)
            self._table.setItem(row, _COL_ID, id_item)

            # Title
            self._table.setItem(row, _COL_TITLE, QTableWidgetItem(issue.title))

            # Category
            cat_name = self._category_map.get(issue.category_id, "—")
            self._table.setItem(row, _COL_CATEGORY, QTableWidgetItem(cat_name))

            # Vendor
            vendor_name = (
                self._vendor_map.get(issue.vendor_id, "—")
                if issue.vendor_id else "—"
            )
            self._table.setItem(row, _COL_VENDOR, QTableWidgetItem(vendor_name))

            # Priority — sortable item + badge overlay
            p_item = QTableWidgetItem()
            p_item.setData(
                Qt.ItemDataRole.UserRole,
                _priority_order.get(issue.priority.value, 9),
            )
            self._table.setItem(row, _COL_PRIORITY, p_item)
            self._table.setCellWidget(row, _COL_PRIORITY, PriorityBadge(issue.priority.value))

            # Status — sortable item + badge overlay
            s_item = QTableWidgetItem(issue.status.value)
            self._table.setItem(row, _COL_STATUS, s_item)
            self._table.setCellWidget(row, _COL_STATUS, StatusBadge(issue.status.value))

            # Created date — friendly format
            created_str = _friendly_date(issue.created_at[:10]) if issue.created_at else "—"
            self._table.setItem(row, _COL_CREATED, QTableWidgetItem(created_str))

            # Age in days
            try:
                created_date = datetime.fromisoformat(issue.created_at).date()
                age = (today - created_date).days
            except (ValueError, TypeError):
                age = 0
            age_item = QTableWidgetItem()
            age_item.setData(Qt.ItemDataRole.DisplayRole, age)
            self._table.setItem(row, _COL_AGE, age_item)

        self._table.done_inserting()

    # ── Interaction handlers ────────────────────────────────────────

    def _on_double_click(self, index) -> None:
        """Emit open_issue_requested with the clicked row's issue ID."""
        row     = index.row()
        id_item = self._table.item(row, _COL_ID)
        if id_item:
            self.open_issue_requested.emit(
                id_item.data(Qt.ItemDataRole.DisplayRole)
            )

    def _show_context_menu(self, pos: QPoint) -> None:
        """Show right-click context menu for the selected row."""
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

        menu.addSeparator()
        act_note = QAction("Add Note…", self)
        menu.addAction(act_note)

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
        act_note.triggered.connect(lambda: self._add_note_dialog(issue_id))

        menu.exec(self._table.viewport().mapToGlobal(pos))

    def _set_status(self, issue_id: int, status: IssueStatus) -> None:
        """Update an issue's status, refresh the view, and notify the main window."""
        extra = {}
        if status == IssueStatus.RESOLVED:
            extra["resolved_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._db.update_issue(issue_id, status=status, **extra)
        self.refresh()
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
        """Update an issue's priority, refresh the view, and notify the main window."""
        self._db.update_issue(issue_id, priority=Priority(priority_str))
        self.refresh()
        self.data_changed.emit()

    def _add_note_dialog(self, issue_id: int) -> None:
        """Prompt for note text and persist it."""
        text, ok = QInputDialog.getMultiLineText(
            self, "Add Note", f"Note for issue #{issue_id}:"
        )
        if ok and text.strip():
            self._db.add_note(issue_id, text.strip())
