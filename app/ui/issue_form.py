"""New Issue / Edit Issue form view."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.database import DatabaseManager
from app.export import ExportManager
from app.models import IssueStatus, Priority

# ──────────────────────────────────────────────────────────────────────
# Style constants
# ──────────────────────────────────────────────────────────────────────

_FIELD_H = 36   # uniform field height (px)

_FORM_STYLE = """
    QLineEdit, QTextEdit, QDoubleSpinBox, QSpinBox, QComboBox {
        background-color: #22222e;
        color: #eeeef5;
        border: 1px solid #2c2c3e;
        border-radius: 6px;
        padding: 6px 10px;
        min-height: 22px;
        selection-background-color: #5b8df6;
        selection-color: #ffffff;
    }
    QLineEdit:focus, QTextEdit:focus,
    QDoubleSpinBox:focus, QSpinBox:focus, QComboBox:focus {
        border-color: #5b8df6;
        background-color: #26263a;
    }
    QLineEdit:disabled, QTextEdit:disabled { color: #32324a; }
    QComboBox::drop-down { border: none; width: 24px; }
    QComboBox QAbstractItemView {
        background-color: #1c1c26;
        color: #eeeef5;
        border: 1px solid #3c3c52;
        selection-background-color: #5b8df6;
        selection-color: #ffffff;
        outline: none;
    }
    QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
    QSpinBox::up-button, QSpinBox::down-button {
        background-color: #2c2c3e;
        border: none;
        width: 18px;
    }
    QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover,
    QSpinBox::up-button:hover, QSpinBox::down-button:hover {
        background-color: #3c3c52;
    }
    QLabel { color: #9494b0; font-size: 12px; }
"""

_FIELD_ERROR_BORDER = (
    "background-color: #22222e; color: #eeeef5;"
    " border: 1px solid #f04848; border-radius: 6px; padding: 6px 10px;"
)

_BTN_PRIMARY = """
    QPushButton {
        background-color: #5b8df6;
        color: #ffffff;
        border: none;
        border-radius: 8px;
        padding: 9px 24px;
        font-weight: 600;
        font-size: 13px;
    }
    QPushButton:hover   { background-color: #7aa3fa; }
    QPushButton:pressed { background-color: #3a6fd8; }
    QPushButton:disabled { background-color: #22222e; color: #52526e; }
"""
_BTN_SECONDARY = """
    QPushButton {
        background-color: #22222e;
        color: #9494b0;
        border: 1px solid #3c3c52;
        border-radius: 8px;
        padding: 9px 24px;
        font-size: 13px;
    }
    QPushButton:hover   { background-color: #2c2c3e; color: #eeeef5; }
    QPushButton:pressed { background-color: #3c3c52; }
"""
_BTN_DANGER = """
    QPushButton {
        background-color: transparent;
        color: #f04848;
        border: 1px solid #f04848;
        border-radius: 8px;
        padding: 9px 24px;
        font-size: 13px;
    }
    QPushButton:hover   { background-color: #3c0e0e; }
    QPushButton:pressed { background-color: #4a1010; }
"""
_BTN_SMALL_REMOVE = """
    QPushButton {
        background-color: transparent;
        color: #52526e;
        border: 1px solid #3c3c52;
        border-radius: 4px;
        padding: 2px 8px;
        font-size: 11px;
    }
    QPushButton:hover { color: #f04848; border-color: #f04848; }
"""
_BTN_SMALL_ACTION = """
    QPushButton {
        background-color: #22222e;
        color: #9494b0;
        border: 1px solid #2c2c3e;
        border-radius: 6px;
        padding: 6px 14px;
        font-size: 12px;
    }
    QPushButton:hover { background-color: #2c2c3e; color: #eeeef5; }
"""

# Sentinel combo item data
_ADD_VENDOR_SENTINEL = -1
_NO_VENDOR           =  0

_PRIORITIES = [("Low", "low"), ("Medium", "medium"), ("High", "high"), ("Urgent", "urgent")]
_STATUSES   = [
    ("Open", "open"), ("In Progress", "in_progress"),
    ("Waiting", "waiting"), ("Resolved", "resolved"), ("Cancelled", "cancelled"),
]
_CURRENCIES = ["LKR", "USD", "EUR", "GBP"]


# ──────────────────────────────────────────────────────────────────────
# Small helper widgets
# ──────────────────────────────────────────────────────────────────────

class _SectionHeader(QWidget):
    """Horizontal divider with an uppercase section label."""

    def __init__(self, text: str, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 18, 0, 6)
        layout.setSpacing(5)

        label = QLabel(text.upper())
        label.setStyleSheet(
            "color: #52526e; font-size: 10px; font-weight: 700; letter-spacing: 1px;"
        )
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet(
            "border: none; background-color: #2c2c3e; max-height: 1px;"
        )
        layout.addWidget(label)
        layout.addWidget(line)


class _FieldWithError(QWidget):
    """Vertical container: input widget + hidden error label below it."""

    def __init__(self, field_widget: QWidget, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)

        self._field = field_widget

        self._error = QLabel()
        self._error.setStyleSheet("color: #ff453a; font-size: 11px;")
        self._error.hide()

        layout.addWidget(self._field)
        layout.addWidget(self._error)

    @property
    def field(self) -> QWidget:
        return self._field

    def show_error(self, message: str) -> None:
        """Mark the field as invalid with a red border and message."""
        self._field.setStyleSheet(_FIELD_ERROR_BORDER)
        self._error.setText(message)
        self._error.show()

    def clear_error(self) -> None:
        """Remove the error state from the field."""
        self._field.setStyleSheet("")
        self._error.hide()


class _AttachRow(QWidget):
    """One row in the attachments list: ext badge + filename + open + remove buttons."""

    remove_clicked = Signal()

    def __init__(self, display_name: str, filepath: Optional[str] = None, parent=None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(8)

        ext = Path(display_name).suffix.lstrip(".").upper() or "FILE"
        badge = QLabel(ext)
        badge.setFixedWidth(36)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            "background-color: #132040; color: #5b8df6; border-radius: 4px;"
            " padding: 1px 0; font-size: 10px; font-weight: 700;"
        )

        name_lbl = QLabel(display_name)
        name_lbl.setStyleSheet("color: #9494b0; font-size: 12px;")
        name_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        layout.addWidget(badge)
        layout.addWidget(name_lbl)

        if filepath:
            open_btn = QPushButton("Open")
            open_btn.setFixedSize(44, 22)
            open_btn.setStyleSheet(_BTN_SMALL_ACTION)
            open_btn.clicked.connect(lambda: os.startfile(filepath))
            layout.addWidget(open_btn)

        remove_btn = QPushButton("✕")
        remove_btn.setFixedSize(26, 22)
        remove_btn.setStyleSheet(_BTN_SMALL_REMOVE)
        remove_btn.clicked.connect(self.remove_clicked)

        layout.addWidget(remove_btn)

        self.setStyleSheet("background-color: #22222e; border-radius: 6px;")
        self.setFixedHeight(36)


class _NoteRow(QWidget):
    """Read-only note entry with a timestamp header."""

    def __init__(self, timestamp: str, note_text: str, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(3)

        ts_lbl = QLabel(timestamp)
        ts_lbl.setStyleSheet("color: #52526e; font-size: 11px;")

        note_lbl = QLabel(note_text)
        note_lbl.setWordWrap(True)
        note_lbl.setStyleSheet("color: #d1d1d6; font-size: 12px;")

        layout.addWidget(ts_lbl)
        layout.addWidget(note_lbl)

        self.setStyleSheet(
            "background-color: #22222e; border-radius: 6px;"
        )


class _LineItemRow(QWidget):
    """One editable row in the Line Items section."""

    remove_clicked = Signal()
    value_changed  = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self._name = QLineEdit()
        self._name.setPlaceholderText("Item name")
        self._name.setFixedHeight(_FIELD_H)

        self._qty = QSpinBox()
        self._qty.setRange(1, 99999)
        self._qty.setValue(1)
        self._qty.setFixedWidth(68)
        self._qty.setFixedHeight(_FIELD_H)

        self._cost = QDoubleSpinBox()
        self._cost.setRange(0.0, 999_999_999.99)
        self._cost.setDecimals(2)
        self._cost.setFixedWidth(120)
        self._cost.setFixedHeight(_FIELD_H)

        self._note = QLineEdit()
        self._note.setPlaceholderText("Note (optional)")
        self._note.setFixedHeight(_FIELD_H)

        remove_btn = QPushButton("✕")
        remove_btn.setFixedSize(30, 30)
        remove_btn.setStyleSheet(_BTN_SMALL_REMOVE)
        remove_btn.clicked.connect(self.remove_clicked)

        layout.addWidget(self._name, 3)
        layout.addWidget(self._qty)
        layout.addWidget(self._cost)
        layout.addWidget(self._note, 2)
        layout.addWidget(remove_btn)

        self._qty.valueChanged.connect(self.value_changed)
        self._cost.valueChanged.connect(self.value_changed)

    # ── Properties ────────────────────────────────────────────────

    @property
    def item_name(self) -> str:
        return self._name.text().strip()

    @property
    def quantity(self) -> int:
        return self._qty.value()

    @property
    def unit_cost(self) -> float:
        return self._cost.value()

    @property
    def note(self) -> Optional[str]:
        return self._note.text().strip() or None

    def line_total(self) -> float:
        return self._qty.value() * self._cost.value()

    def load(
        self,
        item_name: str,
        quantity: int,
        unit_cost: float,
        note: Optional[str],
    ) -> None:
        """Pre-populate all fields from existing data."""
        self._name.setText(item_name)
        self._qty.setValue(quantity)
        self._cost.setValue(unit_cost)
        self._note.setText(note or "")


# ──────────────────────────────────────────────────────────────────────
# Add-Vendor quick dialog
# ──────────────────────────────────────────────────────────────────────

class _AddVendorDialog(QDialog):
    """Quick-add dialog for creating a vendor without leaving the form."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add New Vendor")
        self.setMinimumWidth(420)

        self._name    = QLineEdit()
        self._name.setPlaceholderText("Required")
        self._name.setFixedHeight(_FIELD_H)
        self._contact = QLineEdit()
        self._contact.setFixedHeight(_FIELD_H)
        self._email   = QLineEdit()
        self._email.setFixedHeight(_FIELD_H)
        self._phone   = QLineEdit()
        self._phone.setFixedHeight(_FIELD_H)

        self._error_lbl = QLabel()
        self._error_lbl.setStyleSheet("color: #ff453a; font-size: 11px;")
        self._error_lbl.hide()

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form.setSpacing(10)
        form.setHorizontalSpacing(16)
        form.addRow("Name *",  self._name)
        form.addRow("Contact", self._contact)
        form.addRow("Email",   self._email)
        form.addRow("Phone",   self._phone)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.addLayout(form)
        layout.addWidget(self._error_lbl)
        layout.addWidget(buttons)

    def _validate(self) -> None:
        if not self._name.text().strip():
            self._error_lbl.setText("Vendor name is required.")
            self._error_lbl.show()
            self._name.setFocus()
            return
        self.accept()

    @property
    def vendor_name(self) -> str:
        return self._name.text().strip()

    @property
    def vendor_contact(self) -> Optional[str]:
        return self._contact.text().strip() or None

    @property
    def vendor_email(self) -> Optional[str]:
        return self._email.text().strip() or None

    @property
    def vendor_phone(self) -> Optional[str]:
        return self._phone.text().strip() or None


# ──────────────────────────────────────────────────────────────────────
# Main form view
# ──────────────────────────────────────────────────────────────────────

class IssueFormView(QWidget):
    """Scrollable create / edit form for a single issue.

    Signals:
        issue_saved(int): Emitted with the issue_id after a successful save or update.
        navigate_back:    Emitted when the form wants to return to the Dashboard.
    """

    issue_saved   = Signal(int)
    navigate_back = Signal()

    def __init__(
        self,
        db: DatabaseManager,
        data_root: Path,
        parent=None,
    ) -> None:
        """
        Args:
            db:        Open DatabaseManager instance.
            data_root: ``data/`` directory — attachments folder lives here.
        """
        super().__init__(parent)
        self._db              = db
        self._attachments_dir = data_root / "attachments"

        self._edit_issue_id:          Optional[int]        = None
        self._pending_files:          list[Optional[Path]] = []
        self._removed_attachment_ids: set[int]             = set()
        self._line_item_rows:         list[_LineItemRow]   = []
        self._loading:        bool = False
        self._is_dirty:       bool = False
        self._export_manager: Optional[ExportManager] = None

        self._build_ui()
        self._populate_category_combo()
        self._populate_vendor_combo()

    # ── Public API ──────────────────────────────────────────────────

    @property
    def is_dirty(self) -> bool:
        """True if the form has unsaved changes."""
        return self._is_dirty

    def set_export_manager(self, em: ExportManager) -> None:
        """Inject the export manager used when saving a resolved issue."""
        self._export_manager = em

    def load_new(self) -> None:
        """Reset the form to a blank create-new-issue state."""
        self._edit_issue_id = None
        self._loading = True
        try:
            self._page_title.setText("New Issue")
            self._clear_fields()
            self._populate_vendor_combo()
            self._notes_section.hide()
            self._btn_save_new.show()
            self._btn_save.setText("Save")
            self._status_row.hide()
            self._btn_delete.hide()
        finally:
            self._loading = False
        self._is_dirty = False
        self._title_fw.clear_error()
        self._category_fw.clear_error()
        self._title_fw.field.setFocus()

    def load_issue(self, issue_id: int) -> None:
        """Switch to edit mode and populate every field from the database.

        Args:
            issue_id: Primary key of the issue to edit.
        """
        issue = self._db.get_issue_by_id(issue_id)
        if issue is None:
            return

        self._edit_issue_id = issue_id
        self._loading = True
        self._pending_files.clear()
        self._removed_attachment_ids.clear()

        try:
            self._page_title.setText(f"Edit Issue  \u2022  #{issue_id}")
            self._populate_vendor_combo()

            self._title_fw.field.setText(issue.title)
            self._set_category(issue.category_id)
            self._set_priority(issue.priority.value)

            self._vendor_combo.setCurrentIndex(1)
            if issue.vendor_id:
                self._set_vendor(issue.vendor_id)

            self._desc_edit.setPlainText(issue.description    or "")
            self._device_edit.setText(issue.device_model      or "")
            self._serial_edit.setText(issue.serial_number     or "")
            self._tag_edit.setText(issue.asset_tag             or "")
            self._cost_spin.setValue(issue.cost                or 0.0)
            self._set_currency(issue.currency)
            self._ref_edit.setText(issue.reference_no          or "")
            self._assigned_edit.setText(issue.assigned_to      or "")

            self._rebuild_line_items(issue_id)
            self._rebuild_attach_list(issue_id)
            self._rebuild_notes(issue_id)
            self._notes_section.show()

            self._set_status_combo(issue.status.value)
            self._status_row.show()
            self._btn_delete.show()
            self._btn_save_new.hide()
            self._btn_save.setText("Update")
        finally:
            self._loading = False

        self._is_dirty = False
        self._title_fw.clear_error()
        self._category_fw.clear_error()
        self._title_fw.field.setFocus()

    # ── UI construction ─────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Page header
        header = QWidget()
        header.setFixedHeight(56)
        header.setStyleSheet(
            "background-color: #15151c; border-bottom: 1px solid #2c2c3e;"
        )
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(28, 0, 28, 0)
        self._page_title = QLabel("New Issue")
        self._page_title.setStyleSheet(
            "font-size: 18px; font-weight: 700; color: #eeeef5;"
        )
        h_layout.addWidget(self._page_title)
        h_layout.addStretch()
        root.addWidget(header)

        # Scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("""
            QScrollArea { background-color: #15151c; border: none; }
            QScrollBar:vertical {
                background: transparent; width: 8px;
            }
            QScrollBar::handle:vertical {
                background: #2c2c3e; border-radius: 4px; min-height: 24px;
            }
            QScrollBar::handle:vertical:hover { background: #3c3c52; }
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical { height: 0; }
        """)

        content = QWidget()
        content.setStyleSheet(_FORM_STYLE)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(40, 20, 40, 28)
        content_layout.setSpacing(4)

        self._build_form_sections(content_layout)
        content_layout.addStretch()
        scroll.setWidget(content)
        root.addWidget(scroll)

        # Button bar
        btn_bar = QWidget()
        btn_bar.setFixedHeight(64)
        btn_bar.setStyleSheet(
            "background-color: #15151c; border-top: 1px solid #2c2c3e;"
        )
        btn_layout = QHBoxLayout(btn_bar)
        btn_layout.setContentsMargins(28, 0, 28, 0)
        btn_layout.setSpacing(10)

        self._btn_save     = QPushButton("Save")
        self._btn_save_new = QPushButton("Save && New")
        self._btn_cancel   = QPushButton("Cancel")
        self._btn_delete   = QPushButton("Delete Issue")

        self._btn_save.setStyleSheet(_BTN_PRIMARY)
        self._btn_save_new.setStyleSheet(_BTN_SECONDARY)
        self._btn_cancel.setStyleSheet(_BTN_SECONDARY)
        self._btn_delete.setStyleSheet(_BTN_DANGER)

        for btn in (self._btn_save, self._btn_save_new, self._btn_cancel, self._btn_delete):
            btn.setFixedHeight(38)

        self._btn_save.clicked.connect(self._on_save)
        self._btn_save_new.clicked.connect(self._on_save_and_new)
        self._btn_cancel.clicked.connect(self._on_cancel)
        self._btn_delete.clicked.connect(self._on_delete_issue)
        self._btn_delete.hide()

        btn_layout.addWidget(self._btn_delete)
        btn_layout.addStretch()
        btn_layout.addWidget(self._btn_save)
        btn_layout.addWidget(self._btn_save_new)
        btn_layout.addStretch()
        btn_layout.addWidget(self._btn_cancel)
        root.addWidget(btn_bar)

    def _build_form_sections(self, layout: QVBoxLayout) -> None:
        """Populate the scrollable body with all form sections."""

        # ── Issue Details ──────────────────────────────────────────
        layout.addWidget(_SectionHeader("Issue Details"))

        form1 = QFormLayout()
        form1.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form1.setSpacing(10)
        form1.setHorizontalSpacing(18)

        # Title (required) with inline error
        title_edit = QLineEdit()
        title_edit.setPlaceholderText("e.g., HP Laptop Battery Replacement")
        title_edit.setFixedHeight(_FIELD_H)
        self._title_fw = _FieldWithError(title_edit)
        title_edit.textChanged.connect(lambda: self._title_fw.clear_error())
        title_edit.textChanged.connect(self._mark_dirty)

        # Category (required) with inline error
        self._category_combo = QComboBox()
        self._category_combo.setFixedHeight(_FIELD_H)
        self._category_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._category_fw = _FieldWithError(self._category_combo)
        self._category_combo.currentIndexChanged.connect(
            lambda: self._category_fw.clear_error()
        )
        self._category_combo.currentIndexChanged.connect(self._mark_dirty)

        self._priority_combo = QComboBox()
        self._priority_combo.setFixedHeight(_FIELD_H)
        for label, val in _PRIORITIES:
            self._priority_combo.addItem(label, val)
        self._priority_combo.setCurrentIndex(1)
        self._priority_combo.currentIndexChanged.connect(self._mark_dirty)

        self._status_combo = QComboBox()
        self._status_combo.setFixedHeight(_FIELD_H)
        for label, val in _STATUSES:
            self._status_combo.addItem(label, val)
        self._status_combo.currentIndexChanged.connect(self._mark_dirty)
        # Wrap in a widget so we can show/hide the whole form row
        self._status_row = QWidget()
        _sr_layout = QVBoxLayout(self._status_row)
        _sr_layout.setContentsMargins(0, 0, 0, 0)
        _sr_layout.addWidget(self._status_combo)

        self._vendor_combo = QComboBox()
        self._vendor_combo.setFixedHeight(_FIELD_H)
        self._vendor_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self._desc_edit = QTextEdit()
        self._desc_edit.setPlaceholderText(
            "Describe the issue, what was requested, any context\u2026"
        )
        self._desc_edit.setFixedHeight(96)
        self._desc_edit.textChanged.connect(self._mark_dirty)

        form1.addRow("Title *",     self._title_fw)
        form1.addRow("Category *",  self._category_fw)
        form1.addRow("Priority",    self._priority_combo)
        form1.addRow("Status",      self._status_row)
        form1.addRow("Vendor",      self._vendor_combo)
        form1.addRow("Description", self._desc_edit)
        layout.addLayout(form1)

        # ── Line Items ─────────────────────────────────────────────
        layout.addWidget(_SectionHeader("Line Items"))

        # Column headers
        li_header = QWidget()
        lih_layout = QHBoxLayout(li_header)
        lih_layout.setContentsMargins(0, 0, 30, 0)
        lih_layout.setSpacing(6)
        for text, stretch, fixed_w in [
            ("Item Name", 3, None),
            ("Qty",       0, 68),
            ("Unit Cost", 0, 120),
            ("Note",      2, None),
        ]:
            lbl = QLabel(text)
            lbl.setStyleSheet(
                "color: #52526e; font-size: 11px; font-weight: 700;"
                " letter-spacing: 0.3px;"
            )
            if fixed_w:
                lbl.setFixedWidth(fixed_w)
                lih_layout.addWidget(lbl)
            else:
                lih_layout.addWidget(lbl, stretch)
        layout.addWidget(li_header)

        # Row container
        self._li_container = QWidget()
        self._li_layout    = QVBoxLayout(self._li_container)
        self._li_layout.setContentsMargins(0, 0, 0, 0)
        self._li_layout.setSpacing(4)
        layout.addWidget(self._li_container)

        # Add Item + total row
        li_footer = QWidget()
        lif_layout = QHBoxLayout(li_footer)
        lif_layout.setContentsMargins(0, 4, 0, 0)

        add_item_btn = QPushButton("\uff0b  Add Item")
        add_item_btn.setStyleSheet(_BTN_SMALL_ACTION)
        add_item_btn.setFixedHeight(32)
        add_item_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        add_item_btn.clicked.connect(self._add_blank_line_item)

        self._li_total_lbl = QLabel("Total: LKR 0.00")
        self._li_total_lbl.setStyleSheet("color: #52526e; font-size: 12px;")

        lif_layout.addWidget(add_item_btn)
        lif_layout.addStretch()
        lif_layout.addWidget(self._li_total_lbl)
        layout.addWidget(li_footer)

        # ── Device Details ─────────────────────────────────────────
        layout.addWidget(_SectionHeader("Device Details"))

        form2 = QFormLayout()
        form2.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form2.setSpacing(10)
        form2.setHorizontalSpacing(18)

        self._device_edit = QLineEdit()
        self._serial_edit = QLineEdit()
        self._tag_edit    = QLineEdit()
        self._device_edit.setFixedHeight(_FIELD_H)
        self._serial_edit.setFixedHeight(_FIELD_H)
        self._tag_edit.setFixedHeight(_FIELD_H)
        self._device_edit.setPlaceholderText("e.g., HP ProBook 450 G8")
        self._serial_edit.setPlaceholderText("e.g., 5CD1234ABC")
        self._tag_edit.setPlaceholderText("e.g., AST-LP-0042")

        for w in (self._device_edit, self._serial_edit, self._tag_edit):
            w.textChanged.connect(self._mark_dirty)

        form2.addRow("Device Model",  self._device_edit)
        form2.addRow("Serial Number", self._serial_edit)
        form2.addRow("Asset Tag",     self._tag_edit)
        layout.addLayout(form2)

        # ── Financial & Reference ──────────────────────────────────
        layout.addWidget(_SectionHeader("Financial & Reference"))

        form3 = QFormLayout()
        form3.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form3.setSpacing(10)
        form3.setHorizontalSpacing(18)

        cost_row = QWidget()
        cost_rl  = QHBoxLayout(cost_row)
        cost_rl.setContentsMargins(0, 0, 0, 0)
        cost_rl.setSpacing(8)

        self._cost_spin = QDoubleSpinBox()
        self._cost_spin.setRange(0.0, 999_999_999.99)
        self._cost_spin.setDecimals(2)
        self._cost_spin.setSingleStep(100.0)
        self._cost_spin.setMinimumWidth(130)
        self._cost_spin.setFixedHeight(_FIELD_H)

        self._currency_combo = QComboBox()
        for c in _CURRENCIES:
            self._currency_combo.addItem(c)
        self._currency_combo.setFixedWidth(84)
        self._currency_combo.setFixedHeight(_FIELD_H)

        cost_rl.addWidget(self._cost_spin)
        cost_rl.addWidget(self._currency_combo)
        cost_rl.addStretch()

        self._ref_edit      = QLineEdit()
        self._assigned_edit = QLineEdit()
        self._ref_edit.setFixedHeight(_FIELD_H)
        self._assigned_edit.setFixedHeight(_FIELD_H)
        self._ref_edit.setPlaceholderText("e.g., PO-2026-0150")
        self._assigned_edit.setPlaceholderText("e.g., John / IT Support")

        for w in (self._ref_edit, self._assigned_edit):
            w.textChanged.connect(self._mark_dirty)
        self._cost_spin.valueChanged.connect(self._mark_dirty)
        self._currency_combo.currentIndexChanged.connect(self._mark_dirty)

        form3.addRow("Cost",         cost_row)
        form3.addRow("Reference No", self._ref_edit)
        form3.addRow("Assigned To",  self._assigned_edit)
        layout.addLayout(form3)

        # ── Attachments ────────────────────────────────────────────
        layout.addWidget(_SectionHeader("Attachments"))

        attach_btn = QPushButton("\uff0b  Attach Files\u2026")
        attach_btn.setStyleSheet(_BTN_SMALL_ACTION)
        attach_btn.setFixedHeight(32)
        attach_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        attach_btn.clicked.connect(self._browse_files)

        self._attach_container = QWidget()
        self._attach_layout    = QVBoxLayout(self._attach_container)
        self._attach_layout.setContentsMargins(0, 4, 0, 0)
        self._attach_layout.setSpacing(4)

        layout.addWidget(attach_btn)
        layout.addWidget(self._attach_container)

        # ── Notes (edit mode only) ─────────────────────────────────
        self._notes_section = QWidget()
        notes_vl = QVBoxLayout(self._notes_section)
        notes_vl.setContentsMargins(0, 0, 0, 0)
        notes_vl.setSpacing(6)
        notes_vl.addWidget(_SectionHeader("Notes"))

        self._notes_container = QWidget()
        self._notes_layout    = QVBoxLayout(self._notes_container)
        self._notes_layout.setContentsMargins(0, 0, 0, 0)
        self._notes_layout.setSpacing(6)

        add_note_btn = QPushButton("\uff0b  Add Note\u2026")
        add_note_btn.setStyleSheet(_BTN_SMALL_ACTION)
        add_note_btn.setFixedHeight(32)
        add_note_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        add_note_btn.clicked.connect(self._on_add_note)

        notes_vl.addWidget(self._notes_container)
        notes_vl.addWidget(add_note_btn)
        layout.addWidget(self._notes_section)
        self._notes_section.hide()

        # ── Tab order ──────────────────────────────────────────────
        QWidget.setTabOrder(title_edit, self._category_combo)
        QWidget.setTabOrder(self._category_combo, self._priority_combo)
        QWidget.setTabOrder(self._priority_combo, self._vendor_combo)
        QWidget.setTabOrder(self._vendor_combo, self._desc_edit)
        QWidget.setTabOrder(self._desc_edit, self._device_edit)
        QWidget.setTabOrder(self._device_edit, self._serial_edit)
        QWidget.setTabOrder(self._serial_edit, self._tag_edit)
        QWidget.setTabOrder(self._tag_edit, self._cost_spin)
        QWidget.setTabOrder(self._cost_spin, self._currency_combo)
        QWidget.setTabOrder(self._currency_combo, self._ref_edit)
        QWidget.setTabOrder(self._ref_edit, self._assigned_edit)

    # ── Combo population helpers ────────────────────────────────────

    def _populate_category_combo(self) -> None:
        """Fill category combo with leaf categories only (hierarchical display)."""
        self._category_combo.clear()
        categories = self._db.get_all_categories()
        parent_ids = {c.parent_id for c in categories if c.parent_id is not None}
        name_map   = {c.id: c.name for c in categories}

        for cat in categories:
            if cat.id in parent_ids:
                continue
            display = (
                f"{name_map[cat.parent_id]} \u203a {cat.name}"
                if cat.parent_id is not None
                else cat.name
            )
            self._category_combo.addItem(display, cat.id)

    def _populate_vendor_combo(self) -> None:
        """Fill vendor combo: 'Add New' + '(no vendor)' + sorted vendors."""
        current_id = self._vendor_combo.currentData()

        self._vendor_combo.blockSignals(True)
        self._vendor_combo.clear()
        self._vendor_combo.addItem("\uff0b  Add New Vendor", _ADD_VENDOR_SENTINEL)
        self._vendor_combo.addItem("(no vendor)",          _NO_VENDOR)

        for v in self._db.get_all_vendors():
            self._vendor_combo.addItem(v.name, v.id)

        if isinstance(current_id, int) and current_id > 0:
            idx = self._vendor_combo.findData(current_id)
            self._vendor_combo.setCurrentIndex(idx if idx >= 0 else 1)
        else:
            self._vendor_combo.setCurrentIndex(1)

        self._vendor_combo.blockSignals(False)

        try:
            self._vendor_combo.activated.disconnect(self._on_vendor_activated)
        except RuntimeError:
            pass
        self._vendor_combo.activated.connect(self._on_vendor_activated)

    # ── Combo value setters ─────────────────────────────────────────

    def _set_category(self, category_id: int) -> None:
        idx = self._category_combo.findData(category_id)
        if idx >= 0:
            self._category_combo.setCurrentIndex(idx)

    def _set_priority(self, priority_value: str) -> None:
        idx = self._priority_combo.findData(priority_value)
        if idx >= 0:
            self._priority_combo.setCurrentIndex(idx)

    def _set_vendor(self, vendor_id: int) -> None:
        idx = self._vendor_combo.findData(vendor_id)
        if idx >= 0:
            self._vendor_combo.setCurrentIndex(idx)

    def _set_currency(self, currency: str) -> None:
        idx = self._currency_combo.findText(currency)
        if idx >= 0:
            self._currency_combo.setCurrentIndex(idx)

    def _set_status_combo(self, status_value: str) -> None:
        idx = self._status_combo.findData(status_value)
        if idx >= 0:
            self._status_combo.setCurrentIndex(idx)

    # ── Line items helpers ──────────────────────────────────────────

    def _add_blank_line_item(self) -> None:
        """Append a new empty line-item row to the form."""
        row = _LineItemRow()
        row.remove_clicked.connect(lambda: self._remove_line_item(row))
        row.value_changed.connect(self._update_line_total)
        self._li_layout.addWidget(row)
        self._line_item_rows.append(row)
        self._mark_dirty()

    def _remove_line_item(self, row: _LineItemRow) -> None:
        if row in self._line_item_rows:
            self._line_item_rows.remove(row)
        row.setVisible(False)
        row.deleteLater()
        self._update_line_total()
        self._mark_dirty()

    def _rebuild_line_items(self, issue_id: int) -> None:
        """Clear and reload line items from DB (edit mode)."""
        for row in self._line_item_rows:
            row.deleteLater()
        self._line_item_rows.clear()

        for item in self._db.get_line_items_for_issue(issue_id):
            row = _LineItemRow()
            row.load(item.item_name, item.quantity, item.unit_cost, item.note)
            row.remove_clicked.connect(lambda r=row: self._remove_line_item(r))
            row.value_changed.connect(self._update_line_total)
            self._li_layout.addWidget(row)
            self._line_item_rows.append(row)

        self._update_line_total()

    def _update_line_total(self) -> None:
        """Recalculate and display the sum of all line items; update cost field."""
        total    = sum(r.line_total() for r in self._line_item_rows if r.isVisible())
        currency = self._currency_combo.currentText()
        self._li_total_lbl.setText(f"Total: {currency} {total:,.2f}")
        if self._line_item_rows:
            # Only auto-update cost when there are line items
            self._cost_spin.blockSignals(True)
            self._cost_spin.setValue(total)
            self._cost_spin.blockSignals(False)

    def _collect_line_items(self) -> list[dict]:
        """Return all visible, non-empty line item rows as dicts."""
        return [
            {
                "item_name": r.item_name,
                "quantity":  r.quantity,
                "unit_cost": r.unit_cost,
                "note":      r.note,
            }
            for r in self._line_item_rows
            if r.isVisible() and r.item_name
        ]

    # ── Attachment helpers ──────────────────────────────────────────

    def _clear_attach_list(self) -> None:
        while self._attach_layout.count():
            item = self._attach_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._pending_files.clear()

    def _rebuild_attach_list(self, issue_id: int) -> None:
        self._clear_attach_list()
        self._removed_attachment_ids.clear()

        for att in self._db.get_attachments_for_issue(issue_id):
            full_path = str(self._attachments_dir.parent / att.filepath) if att.filepath else None
            row = _AttachRow(att.filename, filepath=full_path)
            att_id = att.id

            def _make_remove(aid: int, widget: _AttachRow):
                def _do():
                    self._removed_attachment_ids.add(aid)
                    widget.setVisible(False)
                    widget.deleteLater()
                    self._mark_dirty()
                return _do

            row.remove_clicked.connect(_make_remove(att_id, row))
            self._attach_layout.addWidget(row)

    def _add_pending_file_row(self, path: Path) -> None:
        index = len(self._pending_files)
        self._pending_files.append(path)
        row = _AttachRow(path.name)

        def _remove():
            self._pending_files[index] = None
            row.setVisible(False)
            row.deleteLater()
            self._mark_dirty()

        row.remove_clicked.connect(_remove)
        self._attach_layout.addWidget(row)

    def _copy_pending_attachments(self, issue_id: int) -> None:
        dest_dir = self._attachments_dir / str(issue_id)
        dest_dir.mkdir(parents=True, exist_ok=True)

        for src in self._pending_files:
            if src is None:
                continue
            dest = dest_dir / src.name
            counter = 1
            while dest.exists():
                dest = dest_dir / f"{src.stem}_{counter}{src.suffix}"
                counter += 1
            shutil.copy2(src, dest)
            self._db.add_attachment(
                issue_id  = issue_id,
                filename  = src.name,
                filepath  = str(dest.relative_to(self._attachments_dir.parent)),
                file_type = src.suffix.lstrip(".").lower() or None,
            )

    # ── Notes helpers ───────────────────────────────────────────────

    def _rebuild_notes(self, issue_id: int) -> None:
        while self._notes_layout.count():
            item = self._notes_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        notes = self._db.get_notes_for_issue(issue_id)
        if not notes:
            placeholder = QLabel("No notes yet.")
            placeholder.setStyleSheet("color: #3c3c52; font-size: 12px; padding: 4px 0;")
            self._notes_layout.addWidget(placeholder)
        else:
            for note in notes:
                self._notes_layout.addWidget(
                    _NoteRow(note.created_at, note.note)
                )

    # ── Field helpers ───────────────────────────────────────────────

    def _clear_fields(self) -> None:
        self._title_fw.field.clear()
        self._category_combo.setCurrentIndex(0)
        self._priority_combo.setCurrentIndex(1)
        self._vendor_combo.setCurrentIndex(1)
        self._desc_edit.clear()
        self._device_edit.clear()
        self._serial_edit.clear()
        self._tag_edit.clear()
        self._cost_spin.setValue(0.0)
        self._currency_combo.setCurrentIndex(0)
        self._ref_edit.clear()
        self._assigned_edit.clear()
        self._clear_attach_list()

        for row in self._line_item_rows:
            row.deleteLater()
        self._line_item_rows.clear()
        self._update_line_total()

    def _mark_dirty(self, *_) -> None:
        if not self._loading:
            self._is_dirty = True

    def _validate(self) -> bool:
        """Inline validation — marks fields red and returns False if invalid."""
        valid = True

        title_text = self._title_fw.field.text().strip()  # type: ignore[attr-defined]
        if not title_text:
            self._title_fw.show_error("Title is required.")
            valid = False

        if self._category_combo.currentData() is None:
            self._category_fw.show_error("Please select a category.")
            valid = False

        if not valid:
            # Scroll to and focus the first invalid field
            if not title_text:
                self._title_fw.field.setFocus()
            else:
                self._category_combo.setFocus()

        return valid

    def _collect_kwargs(self) -> dict:
        """Build a kwargs dict from current field values for create/update."""
        vendor_id = self._vendor_combo.currentData()
        if vendor_id in (_ADD_VENDOR_SENTINEL, _NO_VENDOR):
            vendor_id = None
        cost_val = self._cost_spin.value()
        kwargs: dict = dict(
            title         = self._title_fw.field.text().strip(),  # type: ignore[attr-defined]
            category_id   = self._category_combo.currentData(),
            description   = self._desc_edit.toPlainText().strip() or None,
            vendor_id     = vendor_id,
            priority      = Priority(self._priority_combo.currentData()),
            device_model  = self._device_edit.text().strip()   or None,
            serial_number = self._serial_edit.text().strip()   or None,
            asset_tag     = self._tag_edit.text().strip()      or None,
            cost          = cost_val if cost_val > 0 else None,
            currency      = self._currency_combo.currentText(),
            reference_no  = self._ref_edit.text().strip()      or None,
            assigned_to   = self._assigned_edit.text().strip() or None,
        )
        # Include status only in edit mode (status_row visible means edit mode)
        if not self._status_row.isHidden():
            kwargs["status"] = IssueStatus(self._status_combo.currentData())
        return kwargs

    # ── Action handlers ─────────────────────────────────────────────

    def _on_vendor_activated(self, index: int) -> None:
        if self._vendor_combo.itemData(index) != _ADD_VENDOR_SENTINEL:
            return
        self._vendor_combo.setCurrentIndex(1)

        dlg = _AddVendorDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        try:
            vendor = self._db.create_vendor(
                name    = dlg.vendor_name,
                contact = dlg.vendor_contact,
                email   = dlg.vendor_email,
                phone   = dlg.vendor_phone,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"Could not create vendor:\n{exc}")
            return

        self._populate_vendor_combo()
        self._set_vendor(vendor.id)
        self._mark_dirty()

    def _browse_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Attach Files", "", "All Files (*.*)"
        )
        for p in paths:
            path = Path(p)
            if path not in [f for f in self._pending_files if f]:
                self._add_pending_file_row(path)
                self._mark_dirty()

    def _on_add_note(self) -> None:
        if self._edit_issue_id is None:
            return
        text, ok = QInputDialog.getMultiLineText(
            self, "Add Note", f"Note for issue #{self._edit_issue_id}:"
        )
        if ok and text.strip():
            self._db.add_note(self._edit_issue_id, text.strip())
            self._rebuild_notes(self._edit_issue_id)

    def _on_save(self) -> None:
        if not self._validate():
            return

        kwargs     = self._collect_kwargs()
        line_items = self._collect_line_items()

        if self._edit_issue_id is None:
            issue = self._db.create_issue(**kwargs)
            if line_items:
                self._db.replace_line_items(issue.id, line_items)
            self._copy_pending_attachments(issue.id)
            self._is_dirty = False
            self.issue_saved.emit(issue.id)
            self.navigate_back.emit()
        else:
            for att_id in self._removed_attachment_ids:
                self._db.delete_attachment(att_id)
            new_status = kwargs.get("status")
            if new_status == IssueStatus.RESOLVED:
                from datetime import datetime as _dt
                kwargs["resolved_at"] = _dt.now().strftime("%Y-%m-%d %H:%M:%S")
            self._db.update_issue(self._edit_issue_id, **kwargs)
            self._db.replace_line_items(self._edit_issue_id, line_items)
            self._copy_pending_attachments(self._edit_issue_id)
            self._is_dirty = False
            saved_id = self._edit_issue_id
            self.issue_saved.emit(saved_id)
            self.navigate_back.emit()
            # Offer export if status was set to resolved
            if new_status == IssueStatus.RESOLVED:
                self._maybe_export(saved_id)

    def _on_save_and_new(self) -> None:
        if not self._validate():
            return

        kwargs     = self._collect_kwargs()
        line_items = self._collect_line_items()
        issue      = self._db.create_issue(**kwargs)
        if line_items:
            self._db.replace_line_items(issue.id, line_items)
        self._copy_pending_attachments(issue.id)

        self.issue_saved.emit(issue.id)
        self.load_new()

    def _on_cancel(self) -> None:
        if self._is_dirty:
            reply = QMessageBox.question(
                self,
                "Discard Changes?",
                "You have unsaved changes. Discard them and go back?",
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if reply != QMessageBox.StandardButton.Discard:
                return
        self._is_dirty = False
        self.navigate_back.emit()

    def _on_delete_issue(self) -> None:
        """Confirm and permanently delete the current issue."""
        if self._edit_issue_id is None:
            return
        reply = QMessageBox.question(
            self,
            "Delete Issue",
            f"Permanently delete Issue #{self._edit_issue_id}?\n\nThis cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._db.delete_issue(self._edit_issue_id)
        self._is_dirty = False
        self.navigate_back.emit()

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
                self, "Exported",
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
                self, "Export Failed",
                f"Could not export issue #{issue_id}:\n\n{message}",
            )
