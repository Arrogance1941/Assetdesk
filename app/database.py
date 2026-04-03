"""SQLite database manager for IT Asset Manager."""

import sqlite3
from pathlib import Path
from typing import Optional

from app.models import (
    Attachment,
    Category,
    Issue,
    IssueLineItem,
    IssueNote,
    IssueStatus,
    Priority,
    Vendor,
)

# ---------------------------------------------------------------------------
# Pre-populated categories
# ---------------------------------------------------------------------------
_SEED_CATEGORIES: list[tuple] = [
    # (id, name, parent_id, export_key)
    (1, "Procurements", None, "procurements"),
    (2, "Hardware", 1, "procurement_hardware"),
    (3, "Software", 1, "procurement_software"),
    (4, "General", 1, "procurement_general"),
    (5, "Rented Laptops", None, "rented_laptops"),
    (6, "Rented Printers", None, "rented_printers"),
    (7, "Repairs / Maintenance", None, "repairs"),
    (8, "Software Licenses", None, "licenses"),
]

_DDL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS categories (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    parent_id   INTEGER REFERENCES categories(id),
    export_key  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vendors (
    id      INTEGER PRIMARY KEY,
    name    TEXT NOT NULL UNIQUE,
    contact TEXT,
    email   TEXT,
    phone   TEXT,
    notes   TEXT
);

CREATE TABLE IF NOT EXISTS issues (
    id              INTEGER PRIMARY KEY,
    title           TEXT NOT NULL,
    description     TEXT,
    category_id     INTEGER NOT NULL REFERENCES categories(id),
    vendor_id       INTEGER REFERENCES vendors(id),
    status          TEXT NOT NULL DEFAULT 'open'
                        CHECK(status IN ('open','in_progress','waiting','resolved','cancelled')),
    priority        TEXT NOT NULL DEFAULT 'medium'
                        CHECK(priority IN ('low','medium','high','urgent')),
    device_model    TEXT,
    serial_number   TEXT,
    asset_tag       TEXT,
    cost            REAL,
    currency        TEXT DEFAULT 'LKR',
    reference_no    TEXT,
    assigned_to     TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    resolved_at     TEXT,
    exported        INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_issues_status   ON issues(status);
CREATE INDEX IF NOT EXISTS idx_issues_category ON issues(category_id);
CREATE INDEX IF NOT EXISTS idx_issues_vendor   ON issues(vendor_id);
CREATE INDEX IF NOT EXISTS idx_issues_created  ON issues(created_at);

CREATE TABLE IF NOT EXISTS issue_notes (
    id          INTEGER PRIMARY KEY,
    issue_id    INTEGER NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
    note        TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS attachments (
    id          INTEGER PRIMARY KEY,
    issue_id    INTEGER NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
    filename    TEXT NOT NULL,
    filepath    TEXT NOT NULL,
    file_type   TEXT,
    added_at    TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS issue_line_items (
    id          INTEGER PRIMARY KEY,
    issue_id    INTEGER NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
    item_name   TEXT NOT NULL,
    quantity    INTEGER NOT NULL DEFAULT 1,
    unit_cost   REAL NOT NULL DEFAULT 0,
    note        TEXT
);
"""


def _row_to_issue(row: sqlite3.Row) -> Issue:
    return Issue(
        id=row["id"],
        title=row["title"],
        description=row["description"],
        category_id=row["category_id"],
        vendor_id=row["vendor_id"],
        status=IssueStatus(row["status"]),
        priority=Priority(row["priority"]),
        device_model=row["device_model"],
        serial_number=row["serial_number"],
        asset_tag=row["asset_tag"],
        cost=row["cost"],
        currency=row["currency"],
        reference_no=row["reference_no"],
        assigned_to=row["assigned_to"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        resolved_at=row["resolved_at"],
        exported=bool(row["exported"]),
    )


def _row_to_vendor(row: sqlite3.Row) -> Vendor:
    return Vendor(
        id=row["id"],
        name=row["name"],
        contact=row["contact"],
        email=row["email"],
        phone=row["phone"],
        notes=row["notes"],
    )


def _row_to_category(row: sqlite3.Row) -> Category:
    return Category(
        id=row["id"],
        name=row["name"],
        export_key=row["export_key"],
        parent_id=row["parent_id"],
    )


def _row_to_note(row: sqlite3.Row) -> IssueNote:
    return IssueNote(
        id=row["id"],
        issue_id=row["issue_id"],
        note=row["note"],
        created_at=row["created_at"],
    )


def _row_to_attachment(row: sqlite3.Row) -> Attachment:
    return Attachment(
        id=row["id"],
        issue_id=row["issue_id"],
        filename=row["filename"],
        filepath=row["filepath"],
        file_type=row["file_type"],
        added_at=row["added_at"],
    )


class DatabaseManager:
    """Manages all SQLite operations for the IT Asset Manager."""

    def __init__(self, db_path: str) -> None:
        """Initialise the database, create tables, and seed categories.

        Args:
            db_path: Absolute path to the SQLite database file.
        """
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        """Open a connection with WAL mode, foreign keys, and row_factory set."""
        conn = sqlite3.connect(str(self._db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self) -> None:
        """Create all tables and seed categories if they don't yet exist."""
        with self._connect() as conn:
            conn.executescript(_DDL)
            for cat_id, name, parent_id, export_key in _SEED_CATEGORIES:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO categories (id, name, parent_id, export_key)
                    VALUES (?, ?, ?, ?)
                    """,
                    (cat_id, name, parent_id, export_key),
                )

    # ------------------------------------------------------------------
    # Categories
    # ------------------------------------------------------------------

    def get_all_categories(self) -> list[Category]:
        """Return all categories ordered by id."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, parent_id, export_key FROM categories ORDER BY id"
            ).fetchall()
        return [_row_to_category(r) for r in rows]

    def get_category_by_id(self, category_id: int) -> Optional[Category]:
        """Return a single category by its primary key, or None if not found.

        Args:
            category_id: The category's primary key.
        """
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, name, parent_id, export_key FROM categories WHERE id = ?",
                (category_id,),
            ).fetchone()
        return _row_to_category(row) if row else None

    # ------------------------------------------------------------------
    # Vendors
    # ------------------------------------------------------------------

    def create_vendor(
        self,
        name: str,
        contact: Optional[str] = None,
        email: Optional[str] = None,
        phone: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Vendor:
        """Insert a new vendor and return the created record.

        Args:
            name: Unique vendor name (required).
            contact: Contact person name.
            email: Contact e-mail address.
            phone: Contact phone number.
            notes: Free-text notes.
        """
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO vendors (name, contact, email, phone, notes)
                VALUES (?, ?, ?, ?, ?)
                """,
                (name, contact, email, phone, notes),
            )
            row = conn.execute(
                "SELECT * FROM vendors WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return _row_to_vendor(row)

    def get_all_vendors(self) -> list[Vendor]:
        """Return all vendors ordered alphabetically by name."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM vendors ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [_row_to_vendor(r) for r in rows]

    def get_vendor_by_id(self, vendor_id: int) -> Optional[Vendor]:
        """Return a vendor by primary key, or None.

        Args:
            vendor_id: The vendor's primary key.
        """
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM vendors WHERE id = ?", (vendor_id,)
            ).fetchone()
        return _row_to_vendor(row) if row else None

    def update_vendor(
        self,
        vendor_id: int,
        name: Optional[str] = None,
        contact: Optional[str] = None,
        email: Optional[str] = None,
        phone: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Optional[Vendor]:
        """Update vendor fields (only non-None arguments are changed).

        Args:
            vendor_id: Primary key of the vendor to update.
            name: New vendor name.
            contact: New contact person.
            email: New e-mail.
            phone: New phone number.
            notes: New notes.

        Returns:
            Updated Vendor, or None if vendor_id does not exist.
        """
        fields: dict[str, object] = {}
        if name is not None:
            fields["name"] = name
        if contact is not None:
            fields["contact"] = contact
        if email is not None:
            fields["email"] = email
        if phone is not None:
            fields["phone"] = phone
        if notes is not None:
            fields["notes"] = notes

        if not fields:
            return self.get_vendor_by_id(vendor_id)

        set_clause = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values()) + [vendor_id]
        with self._connect() as conn:
            conn.execute(
                f"UPDATE vendors SET {set_clause} WHERE id = ?",  # noqa: S608 — no user input in clause
                values,
            )
        return self.get_vendor_by_id(vendor_id)

    def delete_vendor(self, vendor_id: int) -> bool:
        """Delete a vendor by primary key.

        Args:
            vendor_id: Primary key of the vendor to delete.

        Returns:
            True if a row was deleted, False otherwise.
        """
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM vendors WHERE id = ?", (vendor_id,))
        return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Issues
    # ------------------------------------------------------------------

    def create_issue(
        self,
        title: str,
        category_id: int,
        description: Optional[str] = None,
        vendor_id: Optional[int] = None,
        status: IssueStatus = IssueStatus.OPEN,
        priority: Priority = Priority.MEDIUM,
        device_model: Optional[str] = None,
        serial_number: Optional[str] = None,
        asset_tag: Optional[str] = None,
        cost: Optional[float] = None,
        currency: str = "LKR",
        reference_no: Optional[str] = None,
        assigned_to: Optional[str] = None,
    ) -> Issue:
        """Insert a new issue and return the created record.

        Args:
            title: Short summary of the issue (required).
            category_id: FK to categories table (required).
            description: Detailed description.
            vendor_id: FK to vendors table.
            status: Initial status; defaults to OPEN.
            priority: Initial priority; defaults to MEDIUM.
            device_model: Device model name.
            serial_number: Device serial number.
            asset_tag: Internal asset tag.
            cost: Monetary cost.
            currency: Currency code; defaults to LKR.
            reference_no: External reference / PO number.
            assigned_to: Person responsible.
        """
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO issues (
                    title, description, category_id, vendor_id, status, priority,
                    device_model, serial_number, asset_tag, cost, currency,
                    reference_no, assigned_to
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    title, description, category_id, vendor_id,
                    status.value, priority.value,
                    device_model, serial_number, asset_tag, cost, currency,
                    reference_no, assigned_to,
                ),
            )
            row = conn.execute(
                "SELECT * FROM issues WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return _row_to_issue(row)

    def get_issue_by_id(self, issue_id: int) -> Optional[Issue]:
        """Return an issue by primary key, or None.

        Args:
            issue_id: Primary key of the issue.
        """
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM issues WHERE id = ?", (issue_id,)
            ).fetchone()
        return _row_to_issue(row) if row else None

    def get_all_issues(
        self,
        status: Optional[IssueStatus] = None,
        category_id: Optional[int] = None,
        vendor_id: Optional[int] = None,
        priority: Optional[Priority] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        search: Optional[str] = None,
    ) -> list[Issue]:
        """Return issues with optional filters applied.

        All filters are ANDed together. Dates should be ISO-format strings
        (``YYYY-MM-DD`` or ``YYYY-MM-DD HH:MM:SS``).

        Args:
            status: Filter by issue status.
            category_id: Filter by category.
            vendor_id: Filter by vendor.
            priority: Filter by priority.
            date_from: Include only issues created on or after this date.
            date_to: Include only issues created on or before this date.
            search: Case-insensitive substring match against title, description,
                    serial_number, asset_tag, and reference_no.
        """
        clauses: list[str] = []
        params: list[object] = []

        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)
        if category_id is not None:
            clauses.append("category_id = ?")
            params.append(category_id)
        if vendor_id is not None:
            clauses.append("vendor_id = ?")
            params.append(vendor_id)
        if priority is not None:
            clauses.append("priority = ?")
            params.append(priority.value)
        if date_from is not None:
            clauses.append("created_at >= ?")
            params.append(date_from)
        if date_to is not None:
            clauses.append("created_at <= ?")
            params.append(date_to)
        if search is not None:
            pattern = f"%{search}%"
            clauses.append(
                "(i.title LIKE ? OR i.description LIKE ? OR i.device_model LIKE ?"
                " OR i.serial_number LIKE ? OR i.asset_tag LIKE ?"
                " OR i.reference_no LIKE ? OR v.name LIKE ?"
                " OR EXISTS ("
                "   SELECT 1 FROM issue_notes n"
                "   WHERE n.issue_id = i.id AND n.note LIKE ?"
                "))"
            )
            params.extend([pattern] * 8)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            "SELECT i.* FROM issues i"
            " LEFT JOIN vendors v ON i.vendor_id = v.id"
            f" {where} ORDER BY i.created_at DESC"
        )

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [_row_to_issue(r) for r in rows]

    def update_issue(self, issue_id: int, **kwargs: object) -> Optional[Issue]:
        """Update one or more fields on an issue.

        Accepted keyword arguments mirror the issues table columns (except id,
        created_at). Pass only the fields you want to change. updated_at is
        automatically refreshed.

        Args:
            issue_id: Primary key of the issue to update.
            **kwargs: Column-value pairs to update.

        Returns:
            Updated Issue, or None if issue_id does not exist.
        """
        allowed = {
            "title", "description", "category_id", "vendor_id", "status",
            "priority", "device_model", "serial_number", "asset_tag", "cost",
            "currency", "reference_no", "assigned_to", "resolved_at", "exported",
        }
        fields = {k: v for k, v in kwargs.items() if k in allowed}
        if not fields:
            return self.get_issue_by_id(issue_id)

        # Coerce enum values to their string representation
        if "status" in fields and isinstance(fields["status"], IssueStatus):
            fields["status"] = fields["status"].value
        if "priority" in fields and isinstance(fields["priority"], Priority):
            fields["priority"] = fields["priority"].value

        fields["updated_at"] = "datetime('now','localtime')"  # sentinel
        set_parts: list[str] = []
        params: list[object] = []
        for col, val in fields.items():
            if col == "updated_at":
                set_parts.append("updated_at = datetime('now','localtime')")
            else:
                set_parts.append(f"{col} = ?")
                params.append(val)

        params.append(issue_id)
        sql = f"UPDATE issues SET {', '.join(set_parts)} WHERE id = ?"
        with self._connect() as conn:
            conn.execute(sql, params)
        return self.get_issue_by_id(issue_id)

    def delete_issue(self, issue_id: int) -> bool:
        """Delete an issue and its cascaded notes/attachments.

        Args:
            issue_id: Primary key of the issue to delete.

        Returns:
            True if a row was deleted, False otherwise.
        """
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM issues WHERE id = ?", (issue_id,))
        return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Issue Notes
    # ------------------------------------------------------------------

    def add_note(self, issue_id: int, note: str) -> IssueNote:
        """Add a note to an issue and return the created record.

        Args:
            issue_id: FK to the parent issue.
            note: Note text (required).
        """
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO issue_notes (issue_id, note) VALUES (?, ?)",
                (issue_id, note),
            )
            row = conn.execute(
                "SELECT * FROM issue_notes WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return _row_to_note(row)

    def get_notes_for_issue(self, issue_id: int) -> list[IssueNote]:
        """Return all notes for an issue, oldest first.

        Args:
            issue_id: Primary key of the parent issue.
        """
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM issue_notes WHERE issue_id = ? ORDER BY created_at",
                (issue_id,),
            ).fetchall()
        return [_row_to_note(r) for r in rows]

    # ------------------------------------------------------------------
    # Attachments
    # ------------------------------------------------------------------

    def add_attachment(
        self,
        issue_id: int,
        filename: str,
        filepath: str,
        file_type: Optional[str] = None,
    ) -> Attachment:
        """Record a new attachment for an issue and return the created record.

        The caller is responsible for copying the file into the attachments
        directory before calling this method.

        Args:
            issue_id: FK to the parent issue.
            filename: Display filename.
            filepath: Path to the file inside data/attachments/.
            file_type: MIME type or extension hint (e.g. 'pdf', 'image/png').
        """
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO attachments (issue_id, filename, filepath, file_type)
                VALUES (?, ?, ?, ?)
                """,
                (issue_id, filename, filepath, file_type),
            )
            row = conn.execute(
                "SELECT * FROM attachments WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return _row_to_attachment(row)

    def get_attachments_for_issue(self, issue_id: int) -> list[Attachment]:
        """Return all attachments for an issue, oldest first.

        Args:
            issue_id: Primary key of the parent issue.
        """
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM attachments WHERE issue_id = ? ORDER BY added_at",
                (issue_id,),
            ).fetchall()
        return [_row_to_attachment(r) for r in rows]

    def delete_attachment(self, attachment_id: int) -> bool:
        """Delete an attachment record by primary key.

        The caller is responsible for deleting the file from disk.

        Args:
            attachment_id: Primary key of the attachment to delete.

        Returns:
            True if a row was deleted, False otherwise.
        """
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM attachments WHERE id = ?", (attachment_id,)
            )
        return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Line Items
    # ------------------------------------------------------------------

    def get_line_items_for_issue(self, issue_id: int) -> list[IssueLineItem]:
        """Return all line items for an issue, ordered by id.

        Args:
            issue_id: Primary key of the parent issue.
        """
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM issue_line_items WHERE issue_id = ? ORDER BY id",
                (issue_id,),
            ).fetchall()
        return [
            IssueLineItem(
                id=r["id"],
                issue_id=r["issue_id"],
                item_name=r["item_name"],
                quantity=r["quantity"],
                unit_cost=r["unit_cost"],
                note=r["note"],
            )
            for r in rows
        ]

    def replace_line_items(
        self,
        issue_id: int,
        items: list[dict],
    ) -> list[IssueLineItem]:
        """Delete all existing line items for an issue and insert new ones.

        Args:
            issue_id: Primary key of the parent issue.
            items: List of dicts with keys: item_name, quantity, unit_cost,
                   and optionally note.

        Returns:
            The newly created IssueLineItem records.
        """
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM issue_line_items WHERE issue_id = ?", (issue_id,)
            )
            created: list[IssueLineItem] = []
            for item in items:
                cur = conn.execute(
                    """
                    INSERT INTO issue_line_items
                        (issue_id, item_name, quantity, unit_cost, note)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        issue_id,
                        item["item_name"],
                        item.get("quantity", 1),
                        item.get("unit_cost", 0.0),
                        item.get("note"),
                    ),
                )
                row = conn.execute(
                    "SELECT * FROM issue_line_items WHERE id = ?",
                    (cur.lastrowid,),
                ).fetchone()
                created.append(
                    IssueLineItem(
                        id=row["id"],
                        issue_id=row["issue_id"],
                        item_name=row["item_name"],
                        quantity=row["quantity"],
                        unit_cost=row["unit_cost"],
                        note=row["note"],
                    )
                )
        return created

    # ------------------------------------------------------------------
    # Dashboard statistics
    # ------------------------------------------------------------------

    def count_by_status(self) -> dict[str, int]:
        """Return a mapping of status → issue count for all statuses."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM issues GROUP BY status"
            ).fetchall()
        return {r["status"]: r["cnt"] for r in rows}

    def count_created_today(self) -> int:
        """Return the number of issues created today (local date)."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS cnt FROM issues
                WHERE DATE(created_at) = DATE('now', 'localtime')
                """
            ).fetchone()
        return row["cnt"]

    def count_created_this_week(self) -> int:
        """Return the number of issues created in the current calendar week."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS cnt FROM issues
                WHERE DATE(created_at) >= DATE('now', 'localtime', 'weekday 0', '-6 days')
                """
            ).fetchone()
        return row["cnt"]

    def count_created_this_month(self) -> int:
        """Return the number of issues created in the current calendar month."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS cnt FROM issues
                WHERE strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now', 'localtime')
                """
            ).fetchone()
        return row["cnt"]

    def count_resolved_this_month(self) -> int:
        """Return the number of issues resolved in the current calendar month."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS cnt FROM issues
                WHERE status = 'resolved'
                AND strftime('%Y-%m', updated_at) = strftime('%Y-%m', 'now', 'localtime')
                """
            ).fetchone()
        return row["cnt"]
