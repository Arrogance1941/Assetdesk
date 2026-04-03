"""Data models and enums for IT Asset Manager."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class IssueStatus(str, Enum):
    """Lifecycle states for an issue."""

    OPEN = "open"
    IN_PROGRESS = "in_progress"
    WAITING = "waiting"
    RESOLVED = "resolved"
    CANCELLED = "cancelled"


class Priority(str, Enum):
    """Priority levels for an issue."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


@dataclass
class Category:
    """Represents an issue category (pre-populated, not user-created)."""

    id: int
    name: str
    export_key: str
    parent_id: Optional[int] = None


@dataclass
class Vendor:
    """A supplier or service provider."""

    id: int
    name: str
    contact: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    notes: Optional[str] = None


@dataclass
class Issue:
    """A tracked IT asset event: procurement, rental, repair, or license."""

    id: int
    title: str
    category_id: int
    status: IssueStatus
    priority: Priority
    created_at: str
    updated_at: str
    description: Optional[str] = None
    vendor_id: Optional[int] = None
    device_model: Optional[str] = None
    serial_number: Optional[str] = None
    asset_tag: Optional[str] = None
    cost: Optional[float] = None
    currency: str = "LKR"
    reference_no: Optional[str] = None
    assigned_to: Optional[str] = None
    resolved_at: Optional[str] = None
    exported: bool = False


@dataclass
class IssueNote:
    """A timestamped note attached to an issue."""

    id: int
    issue_id: int
    note: str
    created_at: str


@dataclass
class Attachment:
    """A file attachment linked to an issue."""

    id: int
    issue_id: int
    filename: str
    filepath: str
    added_at: str
    file_type: Optional[str] = None


@dataclass
class IssueLineItem:
    """A line item within an issue (e.g., individual items in a procurement)."""

    id: int
    issue_id: int
    item_name: str
    quantity: int
    unit_cost: float
    note: Optional[str] = None
