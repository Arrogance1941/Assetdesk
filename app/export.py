"""Category-aware Excel export for resolved issues.

When an issue is marked resolved the caller can invoke
``ExportManager.export_issue()`` to append a row to the appropriate yearly
.xlsx file.  If the file or the target directory does not yet exist it is
created automatically.  After a successful export the issue's ``exported``
flag is set to 1 in the database.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.database import DatabaseManager
from app.models import Issue

# ---------------------------------------------------------------------------
# Column schemas per export type
# ---------------------------------------------------------------------------

# Each schema is a list of (header_label, field_getter) pairs.
# field_getter receives (issue, vendor_name, category_name, notes_text, line_items_text)
# and must return a scalar value suitable for an Excel cell.

def _fmt_cost(issue: Issue) -> str:
    if issue.cost is None:
        return ""
    return f"{issue.currency} {issue.cost:,.2f}"


def _fmt_date(dt_str: Optional[str]) -> str:
    if not dt_str:
        return ""
    try:
        return datetime.fromisoformat(dt_str).strftime("%Y-%m-%d")
    except ValueError:
        return dt_str[:10]


# Shared base columns used by several schemas
def _base_cols(
    issue: Issue,
    vendor_name: str,
    category_name: str,
    notes_text: str,
    line_items_text: str,
) -> list:
    return [
        issue.id,
        issue.title,
        category_name,
        vendor_name,
        issue.priority.value.title(),
        issue.reference_no or "",
        _fmt_cost(issue),
        issue.assigned_to or "",
        _fmt_date(issue.created_at),
        _fmt_date(issue.resolved_at),
        notes_text,
    ]


_SCHEMA_PROCUREMENT = [
    "ID", "Title", "Category", "Vendor", "Priority",
    "Reference No", "Cost", "Assigned To",
    "Created", "Resolved", "Notes",
    "Device Model", "Serial Number", "Asset Tag", "Description", "Line Items",
]

def _row_procurement(issue, vendor_name, category_name, notes_text, line_items_text):
    return _base_cols(issue, vendor_name, category_name, notes_text, line_items_text) + [
        issue.device_model or "",
        issue.serial_number or "",
        issue.asset_tag or "",
        issue.description or "",
        line_items_text,
    ]


_SCHEMA_RENTED = [
    "ID", "Title", "Category", "Vendor", "Priority",
    "Reference No", "Monthly Cost", "Assigned To",
    "Created", "Resolved", "Notes",
    "Device Model", "Serial Number", "Asset Tag", "Description",
]

def _row_rented(issue, vendor_name, category_name, notes_text, line_items_text):
    return _base_cols(issue, vendor_name, category_name, notes_text, line_items_text) + [
        issue.device_model or "",
        issue.serial_number or "",
        issue.asset_tag or "",
        issue.description or "",
    ]


_SCHEMA_REPAIRS = [
    "ID", "Title", "Category", "Vendor", "Priority",
    "Reference No", "Cost", "Assigned To",
    "Created", "Resolved", "Notes",
    "Device Model", "Serial Number", "Asset Tag", "Description",
]

def _row_repairs(issue, vendor_name, category_name, notes_text, line_items_text):
    return _base_cols(issue, vendor_name, category_name, notes_text, line_items_text) + [
        issue.device_model or "",
        issue.serial_number or "",
        issue.asset_tag or "",
        issue.description or "",
    ]


_SCHEMA_LICENSES = [
    "ID", "Title", "Category", "Vendor", "Priority",
    "Reference No", "Cost", "Assigned To",
    "Created", "Resolved", "Notes",
    "Description",
]

def _row_licenses(issue, vendor_name, category_name, notes_text, line_items_text):
    return _base_cols(issue, vendor_name, category_name, notes_text, line_items_text) + [
        issue.description or "",
    ]


# Map export_key → (schema_headers, row_builder, filename_prefix)
_EXPORT_KEY_CONFIG: dict[str, tuple] = {
    "procurement_hardware": (_SCHEMA_PROCUREMENT, _row_procurement, "Hardware_Procurements"),
    "procurement_software": (_SCHEMA_PROCUREMENT, _row_procurement, "Software_Procurements"),
    "procurement_general":  (_SCHEMA_PROCUREMENT, _row_procurement, "General_Procurements"),
    "rented_laptops":       (_SCHEMA_RENTED,      _row_rented,      "Rented_Laptops"),
    "rented_printers":      (_SCHEMA_RENTED,      _row_rented,      "Rented_Printers"),
    "repairs":              (_SCHEMA_REPAIRS,      _row_repairs,     "Repairs_Maintenance"),
    "licenses":             (_SCHEMA_LICENSES,     _row_licenses,    "Software_Licenses"),
}

# Categories that should get a vendor sub-folder
_VENDOR_SUBFOLDER_KEYS = {"rented_laptops", "rented_printers"}

# Header row styling
_HEADER_FILL  = PatternFill("solid", fgColor="1C3A5C")
_HEADER_FONT  = Font(bold=True, color="F5F5F7", size=10)
_WRAP_ALIGN   = Alignment(wrap_text=True, vertical="top")
_TOP_ALIGN    = Alignment(vertical="top")


def _write_headers(ws, headers: list[str]) -> None:
    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font   = _HEADER_FONT
        cell.fill   = _HEADER_FILL
        cell.alignment = Alignment(vertical="center", horizontal="left", wrap_text=False)

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = (
        f"A1:{get_column_letter(len(headers))}1"
    )
    # Set default column widths
    for col_idx, header in enumerate(headers, start=1):
        col_letter = get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = max(14, len(header) + 4)


def _append_row(ws, row_data: list, headers: list[str]) -> None:
    row_num = ws.max_row + 1
    for col_idx, value in enumerate(row_data, start=1):
        cell = ws.cell(row=row_num, column=col_idx, value=value)
        header = headers[col_idx - 1] if col_idx <= len(headers) else ""
        if header in ("Notes", "Line Items", "Description"):
            cell.alignment = _WRAP_ALIGN
        else:
            cell.alignment = _TOP_ALIGN
    # Set row height
    ws.row_dimensions[row_num].height = 30


class ExportManager:
    """Handles appending resolved issues to category-specific Excel workbooks."""

    def __init__(self, db: DatabaseManager, config: dict) -> None:
        self._db     = db
        self._config = config

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def export_issue(self, issue_id: int) -> tuple[bool, str]:
        """Export a resolved issue to its category Excel file.

        Args:
            issue_id: Primary key of the issue to export.

        Returns:
            (success, message) — success is True on success; message is
            a human-readable result or error string.
        """
        issue = self._db.get_issue_by_id(issue_id)
        if issue is None:
            return False, f"Issue #{issue_id} not found."

        category = self._db.get_category_by_id(issue.category_id)
        if category is None:
            return False, f"Category (id={issue.category_id}) not found."

        export_key = category.export_key
        if export_key not in _EXPORT_KEY_CONFIG:
            return False, (
                f"No export configuration for category '{category.name}' "
                f"(export_key='{export_key}')."
            )

        schema_headers, row_builder, filename_prefix = _EXPORT_KEY_CONFIG[export_key]

        # Resolve the target directory
        try:
            base_dir = Path(self._config["export_base_path"])
            relative  = self._config["export_paths"][export_key]
            target_dir = base_dir / relative
        except KeyError as exc:
            return False, f"Missing config key: {exc}"

        # Optional vendor sub-folder for rentals
        vendor_name = ""
        if issue.vendor_id:
            vendor = self._db.get_vendor_by_id(issue.vendor_id)
            if vendor:
                vendor_name = vendor.name
                if export_key in _VENDOR_SUBFOLDER_KEYS:
                    target_dir = target_dir / vendor_name

        # Get category name
        category_name = category.name

        # Collect notes and line items as text
        notes = self._db.get_notes_for_issue(issue_id)
        notes_text = "\n".join(
            f"[{n.created_at[:10]}] {n.note}" for n in notes
        ) if notes else ""

        line_items = self._db.get_line_items_for_issue(issue_id)
        if line_items:
            parts = []
            for li in line_items:
                subtotal = li.quantity * li.unit_cost
                part = f"{li.item_name} × {li.quantity} @ {issue.currency} {li.unit_cost:,.2f} = {issue.currency} {subtotal:,.2f}"
                if li.note:
                    part += f" ({li.note})"
                parts.append(part)
            line_items_text = "\n".join(parts)
        else:
            line_items_text = ""

        # Build the row data
        row_data = row_builder(
            issue, vendor_name, category_name, notes_text, line_items_text
        )

        # Determine the yearly file path
        year = datetime.now().year
        xlsx_path = target_dir / f"{filename_prefix}_{year}.xlsx"

        # Create directory and workbook if needed
        try:
            target_dir.mkdir(parents=True, exist_ok=True)

            if xlsx_path.exists():
                wb = load_workbook(str(xlsx_path))
                ws = wb.active
            else:
                wb = Workbook()
                ws = wb.active
                ws.title = str(year)
                _write_headers(ws, schema_headers)

            _append_row(ws, row_data, schema_headers)
            wb.save(str(xlsx_path))

        except Exception as exc:  # noqa: BLE001
            return False, f"Failed to write Excel file:\n{exc}"

        # Mark issue as exported
        self._db.update_issue(issue_id, exported=True)

        return True, str(xlsx_path)
