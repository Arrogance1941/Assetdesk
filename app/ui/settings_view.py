"""Settings view — paths, database backup, and bulk export."""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.config import save_config
from app.database import DatabaseManager
from app.export import ExportManager
from app.models import IssueStatus

_FIELD_H = 36

_EXPORT_PATH_LABELS: dict[str, str] = {
    "procurement_hardware": "Hardware Procurements",
    "procurement_software": "Software Procurements",
    "procurement_general":  "General Procurements",
    "rented_laptops":       "Rented Laptops",
    "rented_printers":      "Rented Printers",
    "repairs":              "Repairs / Maintenance",
    "licenses":             "Software Licenses",
}


class SettingsView(QWidget):
    """Application settings: paths, DB backup, and bulk export."""

    def __init__(self, db: DatabaseManager, config: dict, parent=None) -> None:
        super().__init__(parent)
        self._db     = db
        self._config = config
        self._export_manager: ExportManager | None = None
        self._export_path_fields: dict[str, QLineEdit] = {}
        self._build_ui()

    def set_export_manager(self, em: ExportManager) -> None:
        """Inject the export manager used for bulk export."""
        self._export_manager = em

    # ── UI construction ──────────────────────────────────────────────

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background-color: #15151c; border: none; }")

        content = QWidget()
        content.setStyleSheet("background-color: #15151c;")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 24, 28, 32)
        layout.setSpacing(32)

        title = QLabel("Settings")
        title.setStyleSheet("font-size: 22px; font-weight: 700; color: #eeeef5;")
        layout.addWidget(title)

        layout.addWidget(self._build_database_section())
        layout.addWidget(self._build_export_section())
        layout.addWidget(self._build_actions_section())

        # Save button
        save_row = QHBoxLayout()
        save_btn = QPushButton("Save Settings")
        save_btn.setFixedHeight(_FIELD_H)
        save_btn.setMinimumWidth(140)
        save_btn.setStyleSheet("""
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
        save_btn.clicked.connect(self._on_save)
        save_row.addWidget(save_btn)
        save_row.addStretch()
        layout.addLayout(save_row)

        layout.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll)

    # ── Section builders ─────────────────────────────────────────────

    def _build_database_section(self) -> QWidget:
        section, layout = self._make_section("Database")

        layout.addWidget(self._field_label("Database File"))
        db_field = self._make_line_edit(
            self._config.get("db_path", ""), read_only=True
        )
        layout.addWidget(db_field)

        btn_row = QHBoxLayout()
        backup_btn = self._secondary_button("Backup Database Now")
        backup_btn.clicked.connect(self._on_backup_db)
        btn_row.addWidget(backup_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        return section

    def _build_export_section(self) -> QWidget:
        section, layout = self._make_section("Export Paths")

        layout.addWidget(self._field_label("Export Base Path"))
        base_row = QHBoxLayout()
        base_row.setSpacing(8)
        self._export_base_field = self._make_line_edit(
            self._config.get("export_base_path", "")
        )
        browse_btn = self._secondary_button("Browse…")
        browse_btn.setFixedWidth(90)
        browse_btn.clicked.connect(self._on_browse_base)
        base_row.addWidget(self._export_base_field)
        base_row.addWidget(browse_btn)
        layout.addLayout(base_row)

        layout.addSpacing(8)
        layout.addWidget(
            self._field_label("Category Sub-Folders  (relative to base path)")
        )
        layout.addSpacing(4)

        export_paths = self._config.get("export_paths", {})
        for key, friendly in _EXPORT_PATH_LABELS.items():
            row = QHBoxLayout()
            lbl = QLabel(friendly)
            lbl.setStyleSheet("color: #9494b0; font-size: 12px;")
            lbl.setFixedWidth(200)
            field = self._make_line_edit(export_paths.get(key, ""))
            self._export_path_fields[key] = field
            row.addWidget(lbl)
            row.addWidget(field)
            layout.addLayout(row)

        return section

    def _build_actions_section(self) -> QWidget:
        section, layout = self._make_section("Bulk Actions")

        btn_row = QHBoxLayout()
        bulk_btn = self._secondary_button("Export All Unexported Resolved Issues")
        bulk_btn.clicked.connect(self._on_bulk_export)
        btn_row.addWidget(bulk_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        return section

    # ── Widget helpers ───────────────────────────────────────────────

    def _make_section(self, title: str) -> tuple[QWidget, QVBoxLayout]:
        section = QWidget()
        layout = QVBoxLayout(section)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        header = QLabel(title)
        header.setStyleSheet(
            "font-size: 13px; font-weight: 700; color: #eeeef5;"
        )
        layout.addWidget(header)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("background-color: #2c2c3e; max-height: 1px; border: none;")
        layout.addWidget(sep)

        return section, layout

    def _field_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("color: #52526e; font-size: 11px; font-weight: 600;")
        return lbl

    def _make_line_edit(self, value: str = "", read_only: bool = False) -> QLineEdit:
        field = QLineEdit(value)
        field.setFixedHeight(_FIELD_H)
        if read_only:
            field.setReadOnly(True)
            field.setStyleSheet("""
                QLineEdit {
                    background-color: #15151c;
                    color: #52526e;
                    border: 1px solid #2c2c3e;
                    border-radius: 6px;
                    padding: 6px 10px;
                }
            """)
        else:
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
        return field

    def _secondary_button(self, text: str) -> QPushButton:
        btn = QPushButton(text)
        btn.setFixedHeight(_FIELD_H)
        btn.setStyleSheet("""
            QPushButton {
                background-color: #2c2c3e;
                color: #eeeef5;
                border: none;
                border-radius: 6px;
                font-size: 13px;
                padding: 0 16px;
            }
            QPushButton:hover { background-color: #3c3c52; }
        """)
        return btn

    # ── Action handlers ──────────────────────────────────────────────

    def _on_browse_base(self) -> None:
        directory = QFileDialog.getExistingDirectory(
            self, "Select Export Base Folder",
            self._export_base_field.text() or "",
        )
        if directory:
            self._export_base_field.setText(directory)

    def _on_save(self) -> None:
        self._config["export_base_path"] = self._export_base_field.text().strip()
        for key, field in self._export_path_fields.items():
            self._config["export_paths"][key] = field.text().strip()
        try:
            save_config(self._config)
            QMessageBox.information(self, "Saved", "Settings saved successfully.")
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"Could not save settings:\n{exc}")

    def _on_backup_db(self) -> None:
        db_path = Path(self._config.get("db_path", ""))
        if not db_path.exists():
            QMessageBox.warning(self, "Backup", "Database file not found.")
            return
        timestamp   = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = db_path.parent / f"{db_path.stem}_backup_{timestamp}{db_path.suffix}"
        try:
            shutil.copy2(str(db_path), str(backup_path))
            QMessageBox.information(
                self, "Backup Complete",
                f"Database backed up to:\n{backup_path}",
            )
        except Exception as exc:
            QMessageBox.critical(
                self, "Backup Failed", f"Could not back up database:\n{exc}"
            )

    def _on_bulk_export(self) -> None:
        if self._export_manager is None:
            QMessageBox.warning(
                self, "Not Available", "Export manager is not initialised."
            )
            return

        resolved   = self._db.get_all_issues(status=IssueStatus.RESOLVED)
        unexported = [i for i in resolved if not i.exported]

        if not unexported:
            QMessageBox.information(
                self, "Nothing to Export",
                "All resolved issues have already been exported.",
            )
            return

        reply = QMessageBox.question(
            self,
            "Bulk Export",
            f"Export {len(unexported)} unexported resolved issue(s) now?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Yes,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        success_count = 0
        errors: list[str] = []
        for issue in unexported:
            ok, msg = self._export_manager.export_issue(issue.id)
            if ok:
                success_count += 1
            else:
                errors.append(f"Issue #{issue.id}: {msg}")

        summary = f"Exported {success_count} of {len(unexported)} issue(s)."
        if errors:
            summary += f"\n\n{len(errors)} error(s):\n" + "\n".join(errors[:5])
            if len(errors) > 5:
                summary += f"\n… and {len(errors) - 5} more."
            QMessageBox.warning(self, "Bulk Export Complete", summary)
        else:
            QMessageBox.information(self, "Bulk Export Complete", summary)
