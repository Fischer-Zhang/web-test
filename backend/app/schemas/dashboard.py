from __future__ import annotations

from pydantic import BaseModel


class DashboardStats(BaseModel):
    """Mirrors the five stat cards on the Excel 主控台's home screen
    (SteelConsole.RefreshDashboard)."""

    total_grades: int
    active_grades: int
    tolerance_segments: int
    changes_today: int
    active_anneal_conditions: int
