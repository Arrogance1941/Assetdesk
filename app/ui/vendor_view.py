"""Vendor management view — list, CRUD form, and per-vendor issue history."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.database import DatabaseManager
from app.ui.widgets.data_table import DataTable
from app.ui.widgets.status_badge import PriorityBadge, StatusBadge

_FIELD_H = 36

_COLUMNS      = ["ID", "Title", "Category", "Status", "Priority", "Created"]
_COL_ID       = 0
_COL_TITLE    = 1
_COL_CATEGORY = 2
_COL_STATUS   = 3
_COL_PRIORITY = 4
_COL_CREATED  = 5

_MONTHS = [
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


def _friendly_date(iso_date: str) -> str:
    try:
        y, m, d = iso_date[:10].split("-")
        return f"{_MONTHS[int(m)]} {int(d)}, {y}"
    except (ValueError, IndexError):
        return iso_date


class VendorView(QWidget):
    """Two-panel vendor management: list on the left, detail + issues on the right.

    Signals:
        open_issue_requested(int): Emitted with an issue_id on double-click in the
                                   associated-issues table.
    """

    open_issue_requested = Signal(int)

    def __init__(self, db: DatabaseManager, parent=None) -> None:
        super().__init__(parent)
        self._db = db
        self._selected_vendor_id: int | None = None
        self._is_new = False
        self._build_ui()
        self._load_vendor_list()

    def refresh(self) -> None:
        """Reload the vendor list from the database."""
        self._load_vendor_list()

    # ── UI construction ──────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(1)
        splitter.setStyleSheet("QSplitter::handle { background-color: #2c2c3e; }")
        splitter.addWidget(self._build_list_panel())
        splitter.addWidget(self._build_detail_panel())
        splitter.setSizes([220, 980])
        splitter.setCollapsible(0, False)
        splitter.setCollapsible(1, False)

        root.addWidget(splitter)

    def _build_list_panel(self) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(220)
        panel.setStyleSheet("background-color: #15151c;")

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Header
        header = QWidget()
        header.setFixedHeight(56)
        header.setStyleSheet("background-color: #15151c;")
        h_layout = QVBoxLayout(header)
        h_layout.setContentsMargins(18, 0, 18, 0)
        h_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        title_lbl = QLabel("VENDORS")
        title_lbl.setStyleSheet(
            "color: #52526e; font-size: 11px; font-weight: 700; letter-spacing: 0.8px;"
        )
        h_layout.addWidget(title_lbl)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("background-color: #2c2c3e; max-height: 1px; border: none;")

        layout.addWidget(header)
        layout.addWidget(sep)

        # New vendor button
        new_btn = QPushButton("+ New Vendor")
        new_btn.setFixedHeight(36)
        new_btn.setStyleSheet("""
            QPushButton {
                background-color: #5b8df6;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                font-size: 13px;
                font-weight: 600;
                margin: 8px 10px 4px 10px;
            }
            QPushButton:hover   { background-color: #7aa3fa; }
            QPushButton:pressed { background-color: #0060cc; }
        """)
        new_btn.clicked.connect(self._on_new_vendor)
        layout.addWidget(new_btn)

        # Vendor list
        self._vendor_list = QListWidget()
        self._vendor_list.setStyleSheet("""
            QListWidget {
                background-color: #15151c;
                border: none;
                outline: none;
                padding: 4px 0;
            }
            QListWidget::item {
                color: #9494b0;
                font-size: 13px;
                padding: 8px 18px;
                border-radius: 6px;
                margin: 1px 8px;
            }
            QListWidget::item:selected {
                background-color: #2c2c3e;
                color: #eeeef5;
            }
            QListWidget::item:hover:!selected {
                background-color: #22222e;
                color: #eeeef5;
            }
        """)
        self._vendor_list.currentItemChanged.connect(self._on_vendor_selected)
        layout.addWidget(self._vendor_list)

        return panel

    def _build_detail_panel(self) -> QWidget:
        container = QWidget()
        container.setStyleSheet("background-color: #15151c;")
        outer = QVBoxLayout(container)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Placeholder
        self._placeholder = QLabel("Select a vendor or create a new one")
        self._placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._placeholder.setStyleSheet("color: #3c3c52; font-size: 16px;")
        outer.addWidget(self._placeholder)

        # Detail widget
        self._detail_widget = QWidget()
        self._detail_widget.hide()
        layout = QVBoxLayout(self._detail_widget)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        # Vendor name title
        self._detail_title = QLabel("New Vendor")
        self._detail_title.setStyleSheet(
            "font-size: 22px; font-weight: 700; color: #eeeef5;"
        )
        layout.addWidget(self._detail_title)

        # Form fields
        form = QWidget()
        form_layout = QVBoxLayout(form)
        form_layout.setContentsMargins(0, 0, 0, 0)
        form_layout.setSpacing(10)

        self._name_edit    = self._make_field(form_layout, "Name *")
        self._contact_edit = self._make_field(form_layout, "Contact Person")
        self._email_edit   = self._make_field(form_layout, "Email")
        self._phone_edit   = self._make_field(form_layout, "Phone")

        notes_lbl = QLabel("Notes")
        notes_lbl.setStyleSheet("color: #52526e; font-size: 11px; font-weight: 600;")
        self._notes_edit = QTextEdit()
        self._notes_edit.setFixedHeight(80)
        self._notes_edit.setStyleSheet("""
            QTextEdit {
                background-color: #22222e;
                color: #eeeef5;
                border: 1px solid #2c2c3e;
                border-radius: 6px;
                padding: 6px 10px;
            }
            QTextEdit:focus { border-color: #5b8df6; }
        """)
        form_layout.addWidget(notes_lbl)
        form_layout.addWidget(self._notes_edit)
        layout.addWidget(form)

        # Action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self._save_btn = QPushButton("Save")
        self._save_btn.setFixedHeight(_FIELD_H)
        self._save_btn.setMinimumWidth(90)
        self._save_btn.setStyleSheet("""
            QPushButton {
                background-color: #5b8df6;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                font-size: 13px;
                font-weight: 600;
                padding: 0 20px;
            }
            QPushButton:hover { background-color: #7aa3fa; }
        """)
        self._save_btn.clicked.connect(self._on_save)

        self._delete_btn = QPushButton("Delete Vendor")
        self._delete_btn.setFixedHeight(_FIELD_H)
        self._delete_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #f04848;
                border: 1px solid #f04848;
                border-radius: 6px;
                font-size: 13px;
                padding: 0 16px;
            }
            QPushButton:hover { background-color: #3c0e0e; }
        """)
        self._delete_btn.clicked.connect(self._on_delete)

        btn_row.addWidget(self._save_btn)
        btn_row.addWidget(self._delete_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        # Separator
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("background-color: #2c2c3e; max-height: 1px; border: none;")
        layout.addWidget(sep)

        # Associated issues
        issues_lbl = QLabel("Associated Issues")
        issues_lbl.setStyleSheet(
            "font-size: 13px; font-weight: 600; color: #9494b0; letter-spacing: 0.3px;"
        )
        layout.addWidget(issues_lbl)

        self._issues_table = DataTable(_COLUMNS)
        self._issues_table.setColumnWidth(_COL_ID,       44)
        self._issues_table.setColumnWidth(_COL_TITLE,    280)
        self._issues_table.setColumnWidth(_COL_CATEGORY, 160)
        self._issues_table.setColumnWidth(_COL_STATUS,   110)
        self._issues_table.setColumnWidth(_COL_PRIORITY, 90)
        self._issues_table.doubleClicked.connect(self._on_issue_double_click)
        layout.addWidget(self._issues_table)

        outer.addWidget(self._detail_widget)
        return container

    def _make_field(self, parent_layout: QVBoxLayout, label: str) -> QLineEdit:
        lbl = QLabel(label)
        lbl.setStyleSheet("color: #52526e; font-size: 11px; font-weight: 600;")
        field = QLineEdit()
        field.setFixedHeight(_FIELD_H)
        field.setStyleSheet("""
            QLineEdit {
                background-color: #22222e;
                color: #eeeef5;
                border: 1px solid #2c2c3e;
                border-radius: 6px;
                padding: 6px 10px;
            }
            QLineEdit:focus { border-color: #5b8df6; }
        """)
        parent_layout.addWidget(lbl)
        parent_layout.addWidget(field)
        return field

    # ── Data loading ─────────────────────────────────────────────────

    def _load_vendor_list(self) -> None:
        """Reload vendor list, preserving the current selection."""
        selected_id = self._selected_vendor_id

        self._vendor_list.blockSignals(True)
        self._vendor_list.clear()

        vendors = self._db.get_all_vendors()
        all_issues = self._db.get_all_issues()
        issue_counts: dict[int, int] = {}
        for issue in all_issues:
            if issue.vendor_id is not None:
                issue_counts[issue.vendor_id] = issue_counts.get(issue.vendor_id, 0) + 1

        for vendor in vendors:
            count = issue_counts.get(vendor.id, 0)
            text  = f"{vendor.name}  ({count})" if count else vendor.name
            item  = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, vendor.id)
            self._vendor_list.addItem(item)

        if selected_id is not None:
            for i in range(self._vendor_list.count()):
                if self._vendor_list.item(i).data(Qt.ItemDataRole.UserRole) == selected_id:
                    self._vendor_list.setCurrentRow(i)
                    break

        self._vendor_list.blockSignals(False)

    def _load_vendor_detail(self, vendor_id: int) -> None:
        vendor = self._db.get_vendor_by_id(vendor_id)
        if vendor is None:
            return

        self._detail_title.setText(vendor.name)
        self._name_edit.setText(vendor.name)
        self._contact_edit.setText(vendor.contact or "")
        self._email_edit.setText(vendor.email or "")
        self._phone_edit.setText(vendor.phone or "")
        self._notes_edit.setPlainText(vendor.notes or "")
        self._delete_btn.show()

        issues       = self._db.get_all_issues(vendor_id=vendor_id)
        category_map = {c.id: c.name for c in self._db.get_all_categories()}

        self._issues_table.set_row_count_silent(len(issues))
        for row, issue in enumerate(issues):
            id_item = QTableWidgetItem()
            id_item.setData(Qt.ItemDataRole.DisplayRole, issue.id)
            self._issues_table.setItem(row, _COL_ID, id_item)
            self._issues_table.setItem(
                row, _COL_TITLE, QTableWidgetItem(issue.title)
            )
            self._issues_table.setItem(
                row, _COL_CATEGORY,
                QTableWidgetItem(category_map.get(issue.category_id, "—")),
            )

            s_item = QTableWidgetItem(issue.status.value)
            self._issues_table.setItem(row, _COL_STATUS, s_item)
            self._issues_table.setCellWidget(
                row, _COL_STATUS, StatusBadge(issue.status.value)
            )

            p_item = QTableWidgetItem(issue.priority.value)
            self._issues_table.setItem(row, _COL_PRIORITY, p_item)
            self._issues_table.setCellWidget(
                row, _COL_PRIORITY, PriorityBadge(issue.priority.value)
            )

            created = _friendly_date(issue.created_at[:10]) if issue.created_at else "—"
            self._issues_table.setItem(row, _COL_CREATED, QTableWidgetItem(created))

        self._issues_table.done_inserting()

    # ── Interaction handlers ─────────────────────────────────────────

    def _on_new_vendor(self) -> None:
        self._is_new = True
        self._selected_vendor_id = None
        self._vendor_list.clearSelection()
        self._detail_title.setText("New Vendor")
        self._name_edit.clear()
        self._contact_edit.clear()
        self._email_edit.clear()
        self._phone_edit.clear()
        self._notes_edit.clear()
        self._issues_table.set_row_count_silent(0)
        self._issues_table.done_inserting()
        self._delete_btn.hide()
        self._set_detail_visible(True)
        self._name_edit.setFocus()

    def _on_vendor_selected(
        self, current: QListWidgetItem, _prev: QListWidgetItem
    ) -> None:
        if current is None:
            return
        vendor_id = current.data(Qt.ItemDataRole.UserRole)
        self._is_new = False
        self._selected_vendor_id = vendor_id
        self._load_vendor_detail(vendor_id)
        self._set_detail_visible(True)

    def _set_detail_visible(self, visible: bool) -> None:
        self._placeholder.setVisible(not visible)
        self._detail_widget.setVisible(visible)

    def _on_save(self) -> None:
        name = self._name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "Validation", "Vendor name is required.")
            self._name_edit.setFocus()
            return

        contact = self._contact_edit.text().strip() or None
        email   = self._email_edit.text().strip() or None
        phone   = self._phone_edit.text().strip() or None
        notes   = self._notes_edit.toPlainText().strip() or None

        try:
            if self._is_new:
                vendor = self._db.create_vendor(name, contact, email, phone, notes)
                self._is_new = False
                self._selected_vendor_id = vendor.id
            else:
                self._db.update_vendor(
                    self._selected_vendor_id,
                    name=name, contact=contact,
                    email=email, phone=phone, notes=notes,
                )
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"Could not save vendor:\n{exc}")
            return

        self._detail_title.setText(name)
        self._delete_btn.show()
        self._load_vendor_list()

    def _on_delete(self) -> None:
        if self._selected_vendor_id is None:
            return
        vendor = self._db.get_vendor_by_id(self._selected_vendor_id)
        if vendor is None:
            return

        issues = self._db.get_all_issues(vendor_id=self._selected_vendor_id)
        if issues:
            QMessageBox.warning(
                self,
                "Cannot Delete",
                f"'{vendor.name}' has {len(issues)} associated issue(s).\n"
                "Reassign or delete those issues before removing this vendor.",
            )
            return

        reply = QMessageBox.question(
            self,
            "Delete Vendor",
            f"Delete '{vendor.name}'? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._db.delete_vendor(self._selected_vendor_id)
        self._selected_vendor_id = None
        self._is_new = False
        self._set_detail_visible(False)
        self._load_vendor_list()

    def _on_issue_double_click(self, index) -> None:
        id_item = self._issues_table.item(index.row(), _COL_ID)
        if id_item:
            self.open_issue_requested.emit(
                id_item.data(Qt.ItemDataRole.DisplayRole)
            )
