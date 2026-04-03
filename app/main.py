"""Entry point for IT Asset Manager."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from app.config import load_config
from app.database import DatabaseManager
from app.ui.main_window import MainWindow

# ──────────────────────────────────────────────────────────────────────
# Apple-inspired dark theme
# ──────────────────────────────────────────────────────────────────────

_STYLESHEET = """
/* ── Base ──────────────────────────────────────────────────────── */
QWidget {
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
    color: #eeeef5;
    background-color: #15151c;
}

/* ── Text inputs ────────────────────────────────────────────────── */
QLineEdit, QTextEdit, QPlainTextEdit {
    background-color: #22222e;
    color: #eeeef5;
    border: 1px solid #2c2c3e;
    border-radius: 6px;
    padding: 6px 10px;
    selection-background-color: #5b8df6;
    selection-color: #ffffff;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border-color: #5b8df6;
    background-color: #26263a;
}
QLineEdit:disabled, QTextEdit:disabled { color: #32324a; }
QLineEdit::placeholder { color: #3c3c52; }

/* ── Spin boxes ─────────────────────────────────────────────────── */
QDoubleSpinBox, QSpinBox {
    background-color: #22222e;
    color: #eeeef5;
    border: 1px solid #2c2c3e;
    border-radius: 6px;
    padding: 6px 10px;
    selection-background-color: #5b8df6;
}
QDoubleSpinBox:focus, QSpinBox:focus { border-color: #5b8df6; }
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
QSpinBox::up-button, QSpinBox::down-button {
    background-color: #2c2c3e;
    border: none;
    width: 18px;
    border-radius: 2px;
}
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover,
QSpinBox::up-button:hover, QSpinBox::down-button:hover {
    background-color: #3c3c52;
}

/* ── Combo boxes ────────────────────────────────────────────────── */
QComboBox {
    background-color: #22222e;
    color: #eeeef5;
    border: 1px solid #2c2c3e;
    border-radius: 6px;
    padding: 6px 10px;
    min-height: 22px;
}
QComboBox:focus { border-color: #5b8df6; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView {
    background-color: #1c1c26;
    color: #eeeef5;
    border: 1px solid #3c3c52;
    border-radius: 8px;
    selection-background-color: #5b8df6;
    selection-color: #ffffff;
    outline: none;
    padding: 4px;
}
QComboBox QAbstractItemView::item {
    padding: 6px 10px;
    border-radius: 4px;
    min-height: 22px;
}
QComboBox QAbstractItemView::item:hover {
    background-color: #28283a;
}

/* ── Scrollbars ─────────────────────────────────────────────────── */
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #2c2c3e;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover { background: #3c3c52; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal {
    background: transparent;
    height: 8px;
}
QScrollBar::handle:horizontal {
    background: #2c2c3e;
    border-radius: 4px;
    min-width: 24px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

/* ── Menus ──────────────────────────────────────────────────────── */
QMenu {
    background-color: #1c1c26;
    color: #eeeef5;
    border: 1px solid #3c3c52;
    border-radius: 10px;
    padding: 4px;
}
QMenu::item {
    padding: 8px 16px;
    border-radius: 5px;
}
QMenu::item:selected {
    background-color: #5b8df6;
    color: #ffffff;
}
QMenu::separator {
    background-color: #2c2c3e;
    height: 1px;
    margin: 4px 8px;
}

/* ── Tooltips ───────────────────────────────────────────────────── */
QToolTip {
    background-color: #1c1c26;
    color: #eeeef5;
    border: 1px solid #3c3c52;
    border-radius: 6px;
    padding: 5px 10px;
    font-size: 12px;
}

/* ── Dialogs ────────────────────────────────────────────────────── */
QDialog         { background-color: #15151c; }
QMessageBox     { background-color: #1c1c26; }
QInputDialog    { background-color: #1c1c26; }
QFileDialog     { background-color: #15151c; }

/* ── Dialog button boxes ────────────────────────────────────────── */
QDialogButtonBox QPushButton {
    background-color: #22222e;
    color: #eeeef5;
    border: 1px solid #3c3c52;
    border-radius: 6px;
    padding: 7px 20px;
    min-width: 70px;
    font-size: 13px;
}
QDialogButtonBox QPushButton:hover { background-color: #2c2c3e; }
QDialogButtonBox QPushButton:default {
    background-color: #5b8df6;
    color: #ffffff;
    border: none;
}
QDialogButtonBox QPushButton:default:hover { background-color: #7aa3fa; }

/* ── Message box buttons ────────────────────────────────────────── */
QMessageBox QPushButton {
    background-color: #22222e;
    color: #eeeef5;
    border: 1px solid #3c3c52;
    border-radius: 6px;
    padding: 7px 20px;
    min-width: 80px;
}
QMessageBox QPushButton:hover   { background-color: #2c2c3e; }
QMessageBox QPushButton:default { background-color: #5b8df6; color: #ffffff; border: none; }
QMessageBox QPushButton:default:hover { background-color: #7aa3fa; }

/* ── Progress bar ───────────────────────────────────────────────── */
QProgressBar {
    background-color: #22222e;
    border-radius: 4px;
    text-align: center;
    color: #eeeef5;
}
QProgressBar::chunk {
    background-color: #5b8df6;
    border-radius: 4px;
}
"""


def _build_palette() -> QPalette:
    """Construct a QPalette matching the Apple dark colour scheme."""
    p = QPalette()
    bg     = QColor("#15151c")
    bg2    = QColor("#1c1c26")
    text   = QColor("#eeeef5")
    dim    = QColor("#52526e")
    accent = QColor("#5b8df6")
    white  = QColor("#ffffff")

    p.setColor(QPalette.ColorRole.Window,          bg)
    p.setColor(QPalette.ColorRole.WindowText,      text)
    p.setColor(QPalette.ColorRole.Base,            bg2)
    p.setColor(QPalette.ColorRole.AlternateBase,   QColor("#13131a"))
    p.setColor(QPalette.ColorRole.Text,            text)
    p.setColor(QPalette.ColorRole.BrightText,      white)
    p.setColor(QPalette.ColorRole.Button,          bg2)
    p.setColor(QPalette.ColorRole.ButtonText,      text)
    p.setColor(QPalette.ColorRole.Highlight,       accent)
    p.setColor(QPalette.ColorRole.HighlightedText, white)
    p.setColor(QPalette.ColorRole.ToolTipBase,     bg2)
    p.setColor(QPalette.ColorRole.ToolTipText,     text)
    p.setColor(QPalette.ColorRole.PlaceholderText, dim)
    p.setColor(QPalette.ColorRole.Link,            accent)
    return p


def main() -> None:
    """Initialise the application and show the main window."""
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setPalette(_build_palette())
    app.setStyleSheet(_STYLESHEET)

    config    = load_config()
    db        = DatabaseManager(config["db_path"])
    data_root = Path(config["db_path"]).parent

    window = MainWindow(db, data_root, config)
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
