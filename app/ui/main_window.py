"""Main application window with sidebar navigation and stacked content area."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.database import DatabaseManager
from app.export import ExportManager
from app.ui.dashboard import DashboardView
from app.ui.issue_form import IssueFormView
from app.ui.search_view import SearchView
from app.ui.settings_view import SettingsView
from app.ui.vendor_view import VendorView

# Page indices in the stacked widget
_PAGE_DASHBOARD = 0
_PAGE_FORM      = 1   # shared for New Issue and Edit Issue
_PAGE_SEARCH    = 2
_PAGE_VENDORS   = 3
_PAGE_SETTINGS  = 4



class _NavButton(QPushButton):
    """Sidebar navigation button — macOS-style rounded-rect active state."""

    def __init__(self, text: str, parent=None) -> None:
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(36)
        self._apply_style(active=False)

    def _apply_style(self, active: bool) -> None:
        if active:
            self.setStyleSheet("""
                QPushButton {
                    background: qlineargradient(
                        x1:0, y1:0, x2:1, y2:0,
                        stop:0   rgba(91,141,246,0.22),
                        stop:0.1 rgba(30,30,42,1),
                        stop:1   rgba(30,30,42,1)
                    );
                    color: #eeeef5;
                    text-align: left;
                    padding: 7px 14px;
                    border: none;
                    border-left: 3px solid #5b8df6;
                    font-size: 13px;
                    font-weight: 600;
                    border-radius: 0px;
                    margin: 1px 0px;
                }
            """)
        else:
            self.setStyleSheet("""
                QPushButton {
                    background-color: transparent;
                    color: #9494b0;
                    text-align: left;
                    padding: 7px 14px;
                    border: none;
                    border-left: 3px solid transparent;
                    font-size: 13px;
                    border-radius: 0px;
                    margin: 1px 0px;
                }
                QPushButton:hover {
                    background-color: #1c1c26;
                    color: #eeeef5;
                }
            """)

    def setChecked(self, checked: bool) -> None:  # noqa: N802
        super().setChecked(checked)
        self._apply_style(active=checked)


class _StatLine(QWidget):
    """Single label-value row in the sidebar quick stats."""

    def __init__(self, label: str, parent=None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 1, 18, 1)

        self._label = QLabel(label)
        self._label.setStyleSheet("color: #52526e; font-size: 11px;")

        self._value = QLabel("0")
        self._value.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self._value.setStyleSheet(
            "color: #9494b0; font-size: 11px; font-weight: 600;"
        )

        layout.addWidget(self._label)
        layout.addWidget(self._value)

    def set_value(self, value: int) -> None:
        """Update the numeric count displayed."""
        self._value.setText(str(value))


class MainWindow(QMainWindow):
    """Top-level window: sidebar + stacked content area."""

    def __init__(self, db: DatabaseManager, data_root: Path, config: dict) -> None:
        """
        Args:
            db:        Open DatabaseManager instance.
            data_root: Path to the ``data/`` directory used for attachments.
            config:    Loaded application configuration dictionary.
        """
        super().__init__()
        self._db             = db
        self._data_root      = data_root
        self._config         = config
        self._export_manager = ExportManager(db, config)
        self._setWindowProperties()
        self._build_ui()
        self._setup_shortcuts()
        self._setup_statusbar()
        self._refresh_sidebar_stats()

    # ── Window setup ────────────────────────────────────────────────

    def _setWindowProperties(self) -> None:
        self.setWindowTitle("IT Asset Manager")
        self.setMinimumSize(1200, 700)
        self.resize(1400, 820)

    # ── UI construction ─────────────────────────────────────────────

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)

        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addWidget(self._build_sidebar())

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.VLine)
        divider.setFixedWidth(1)
        divider.setStyleSheet("background-color: #2c2c3e;")
        root_layout.addWidget(divider)

        root_layout.addWidget(self._build_content())

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setFixedWidth(210)
        sidebar.setStyleSheet("background-color: #15151c;")

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # App title
        title_area = QWidget()
        title_area.setFixedHeight(56)
        title_area.setStyleSheet("background-color: #15151c;")
        t_layout = QVBoxLayout(title_area)
        t_layout.setContentsMargins(18, 0, 18, 0)
        app_title = QLabel("IT Asset Manager")
        app_title.setStyleSheet(
            "color: #52526e; font-size: 11px; font-weight: 700;"
            " letter-spacing: 0.8px; text-transform: uppercase;"
        )
        t_layout.addWidget(app_title)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("background-color: #2c2c3e; max-height: 1px; border: none;")

        layout.addWidget(title_area)
        layout.addWidget(sep)
        layout.addSpacing(8)

        # Navigation buttons
        self._nav_buttons: list[_NavButton] = []

        nav_items = [
            ("Dashboard", _PAGE_DASHBOARD),
            ("New Issue", _PAGE_FORM),
            ("Search",    _PAGE_SEARCH),
            ("Vendors",   _PAGE_VENDORS),
            ("Settings",  _PAGE_SETTINGS),
        ]

        for label, page_idx in nav_items:
            btn = _NavButton(label)
            btn.clicked.connect(lambda _, idx=page_idx: self._navigate(idx))
            layout.addWidget(btn)
            self._nav_buttons.append(btn)

        # Override "New Issue" button
        self._nav_buttons[1].clicked.disconnect()
        self._nav_buttons[1].clicked.connect(self._on_new_issue_click)

        layout.addStretch()

        # Quick stats
        sep2 = QFrame()
        sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet("background-color: #2c2c3e; max-height: 1px; border: none;")
        layout.addWidget(sep2)
        layout.addSpacing(8)

        stats_header = QLabel("QUICK STATS")
        stats_header.setStyleSheet(
            "color: #32324a; font-size: 9px; font-weight: 700; letter-spacing: 1.2px;"
        )
        stats_header.setContentsMargins(18, 0, 18, 0)
        layout.addWidget(stats_header)
        layout.addSpacing(4)

        self._stat_open     = _StatLine("Open")
        self._stat_progress = _StatLine("In Progress")
        self._stat_waiting  = _StatLine("Waiting")
        self._stat_resolved = _StatLine("Resolved (month)")

        for stat in (
            self._stat_open, self._stat_progress,
            self._stat_waiting, self._stat_resolved,
        ):
            layout.addWidget(stat)

        layout.addSpacing(16)
        return sidebar

    def _build_content(self) -> QStackedWidget:
        self._stack = QStackedWidget()
        self._stack.setStyleSheet("background-color: #15151c;")

        # 0 — Dashboard
        self._dashboard = DashboardView(self._db)
        self._dashboard.set_export_manager(self._export_manager)
        self._dashboard.open_issue_requested.connect(self.open_issue_for_edit)
        self._dashboard.data_changed.connect(self._refresh_sidebar_stats)
        self._stack.addWidget(self._dashboard)

        # 1 — Issue form (create & edit)
        self._issue_form = IssueFormView(self._db, self._data_root)
        self._issue_form.set_export_manager(self._export_manager)
        self._issue_form.navigate_back.connect(
            lambda: self._navigate(_PAGE_DASHBOARD)
        )
        self._issue_form.issue_saved.connect(self._on_issue_saved)
        self._stack.addWidget(self._issue_form)

        # 2 — Search view
        self._search_view = SearchView(self._db)
        self._search_view.set_export_manager(self._export_manager)
        self._search_view.open_issue_requested.connect(self.open_issue_for_edit)
        self._search_view.data_changed.connect(self._refresh_sidebar_stats)
        self._stack.addWidget(self._search_view)

        # 3 — Vendor management
        self._vendor_view = VendorView(self._db)
        self._vendor_view.open_issue_requested.connect(self.open_issue_for_edit)
        self._stack.addWidget(self._vendor_view)

        # 4 — Settings
        self._settings_view = SettingsView(self._db, self._config)
        self._settings_view.set_export_manager(self._export_manager)
        self._stack.addWidget(self._settings_view)

        return self._stack

    # ── Navigation ──────────────────────────────────────────────────

    def _navigate(self, page_idx: int) -> None:
        """Switch to the given page and update sidebar button states."""
        self._stack.setCurrentIndex(page_idx)

        for i, btn in enumerate(self._nav_buttons):
            btn.setChecked(i == page_idx)

        if page_idx == _PAGE_DASHBOARD:
            self._dashboard.refresh()
        elif page_idx == _PAGE_SEARCH:
            self._search_view.refresh_combos()
        elif page_idx == _PAGE_VENDORS:
            self._vendor_view.refresh()

        self._refresh_sidebar_stats()

        _view_names = {
            _PAGE_DASHBOARD: "Dashboard",
            _PAGE_FORM:      "Issue",
            _PAGE_SEARCH:    "Search",
            _PAGE_VENDORS:   "Vendors",
            _PAGE_SETTINGS:  "Settings",
        }
        self._status_view_lbl.setText(_view_names.get(page_idx, ""))

    def _on_new_issue_click(self) -> None:
        """Handle the 'New Issue' sidebar button.

        Confirms discard if the form currently has unsaved changes.
        """
        if (
            self._stack.currentIndex() == _PAGE_FORM
            and self._issue_form.is_dirty
        ):
            reply = QMessageBox.question(
                self,
                "Discard Changes?",
                "The current form has unsaved changes.\nDiscard and start a new issue?",
                QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if reply != QMessageBox.StandardButton.Discard:
                return

        self._issue_form.load_new()
        self._navigate(_PAGE_FORM)

    def open_issue_for_edit(self, issue_id: int) -> None:
        """Load an existing issue into the form and switch to it.

        Args:
            issue_id: Primary key of the issue to edit.
        """
        self._issue_form.load_issue(issue_id)
        self._navigate(_PAGE_FORM)

    # ── Signal handlers ─────────────────────────────────────────────

    def _on_issue_saved(self, _issue_id: int) -> None:
        """Refresh sidebar stats whenever an issue is created or updated."""
        self._refresh_sidebar_stats()

    def _refresh_sidebar_stats(self) -> None:
        """Pull latest counts from the DB and update the sidebar stat rows."""
        counts = self._db.count_by_status()
        self._stat_open.set_value(counts.get("open", 0))
        self._stat_progress.set_value(counts.get("in_progress", 0))
        self._stat_waiting.set_value(counts.get("waiting", 0))
        self._stat_resolved.set_value(self._db.count_resolved_this_month())

    def _setup_shortcuts(self) -> None:
        """Register global keyboard shortcuts."""
        QShortcut(QKeySequence("Ctrl+N"), self).activated.connect(
            self._on_new_issue_click
        )
        QShortcut(QKeySequence("Ctrl+F"), self).activated.connect(
            lambda: self._navigate(_PAGE_SEARCH)
        )
        QShortcut(QKeySequence("Ctrl+D"), self).activated.connect(
            lambda: self._navigate(_PAGE_DASHBOARD)
        )

    def _setup_statusbar(self) -> None:
        """Configure the bottom status bar."""
        sb = self.statusBar()
        sb.setStyleSheet("""
            QStatusBar {
                background-color: #15151c;
                color: #52526e;
                border-top: 1px solid #2c2c3e;
                font-size: 11px;
                padding: 0 8px;
            }
            QStatusBar::item { border: none; }
        """)

        self._status_view_lbl = QLabel("")
        self._status_view_lbl.setStyleSheet("color: #52526e; font-size: 11px;")

        db_path = self._config.get("db_path", "")
        self._status_db_lbl = QLabel(db_path)
        self._status_db_lbl.setStyleSheet("color: #32324a; font-size: 11px;")

        sb.addWidget(self._status_view_lbl)
        sb.addPermanentWidget(self._status_db_lbl)

    def showEvent(self, event) -> None:  # noqa: N802
        """Activate the Dashboard on first show."""
        super().showEvent(event)
        self._navigate(_PAGE_DASHBOARD)
