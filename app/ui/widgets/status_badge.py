"""Colored badge widgets for displaying issue status and priority."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

# ── Status colors ────────────────────────────────────────────────────
# bg is a dim tint of the accent; fg is a vivid saturated version
_STATUS_COLORS: dict[str, tuple[str, str]] = {
    "open":        ("#132040", "#5b8df6"),   # vivid blue
    "in_progress": ("#3a2008", "#f5a623"),   # vivid amber
    "waiting":     ("#2e2600", "#f0cc10"),   # vivid yellow
    "resolved":    ("#082e1c", "#11d97e"),   # vivid green
    "cancelled":   ("#1e1e28", "#52526e"),   # muted gray
}

# ── Priority colors ──────────────────────────────────────────────────
_PRIORITY_COLORS: dict[str, tuple[str, str]] = {
    "low":    ("#082e1c", "#11d97e"),   # green
    "medium": ("#132040", "#5b8df6"),   # blue
    "high":   ("#3a2008", "#f5a623"),   # amber
    "urgent": ("#3c0e0e", "#f04848"),   # red
}

_BADGE_STYLE = (
    "border-radius: 5px;"
    "padding: 2px 9px;"
    "font-size: 11px;"
    "font-weight: 700;"
    "letter-spacing: 0.3px;"
)


class StatusBadge(QLabel):
    """Pill-shaped label that renders an issue status with a background color."""

    def __init__(self, status: str, parent=None) -> None:
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_status(status)

    def set_status(self, status: str) -> None:
        bg, fg = _STATUS_COLORS.get(status, ("#1e1e28", "#9494b0"))
        self.setText(status.replace("_", " ").title())
        self.setStyleSheet(f"background-color: {bg}; color: {fg}; {_BADGE_STYLE}")


class PriorityBadge(QLabel):
    """Pill-shaped label that renders a priority level with a background color."""

    def __init__(self, priority: str, parent=None) -> None:
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_priority(priority)

    def set_priority(self, priority: str) -> None:
        bg, fg = _PRIORITY_COLORS.get(priority, ("#1e1e28", "#9494b0"))
        self.setText(priority.title())
        self.setStyleSheet(f"background-color: {bg}; color: {fg}; {_BADGE_STYLE}")
