from __future__ import annotations

from enum import Enum

from pydantic import BaseModel


class CatalogStatus(str, Enum):
    built = "built"  # its defaults are managed, and there are some in use
    empty = "empty"  # there is a page for them, but nothing in use on it yet
    missing = "missing"  # managed, but no table is linked to it
    broken = "broken"  # a link can't be counted: its configuration is wrong
    unmanaged = "unmanaged"  # not marked as managed, yet there is data
    none = "none"  # nothing to manage


class CatalogLink(BaseModel):
    """One table (or part of one) that holds an item's defaults."""

    source_table: str
    # Rows in use, and all rows; None when they could not be counted.
    active: int | None
    total: int | None
    problem: str | None


class CatalogItem(BaseModel):
    item_code: str
    parent_code: str | None
    level_no: int
    attr_name: str
    type_name: str
    item_name: str
    short_name: str | None
    manages_quality: bool
    manages_default: bool
    mgmt_level: str | None
    default_group: str | None
    note: str | None
    status: CatalogStatus
    # Summed over `links`.
    active: int
    total: int
    links: list[CatalogLink]
