"""How values are written out as text, in change_log and in error messages.

change_log is one table that both Excel and this app append to, and people
filter and read the two side by side, so the wording has to match VBA's
ConsoleCore.ShowV/ChangeNote exactly: "欄位 原值 舊->新", a blank shown as
"(空)", a number without trailing zeros.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

BLANK = "(空)"


def plain_number(value: Decimal | float | int) -> str:
    """16.0 -> "16", Decimal("0.070") -> "0.07", 1000000 -> "1000000" (never
    "1e+06", which is what "%g" makes of it)."""
    d = value if isinstance(value, Decimal) else Decimal(str(value))
    if not d.is_finite():
        return str(value)
    text = format(d, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("", "-", "-0") else text


def number_text(value: object) -> str:
    """plain_number() for something that may still be the raw text a user
    typed ("16.00" -> "16"); text that is no number comes back unchanged."""
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, (Decimal, float, int)):
        raw = str(value).strip()
        try:
            return plain_number(Decimal(raw)) if raw else ""
        except InvalidOperation:
            return raw
    return plain_number(value)


def show(value: object) -> str:
    """One value inside a change note. Port of VBA ShowV."""
    if isinstance(value, (Decimal, float, int)) and not isinstance(value, bool):
        return plain_number(value)
    text = "" if value is None else str(value).strip()
    return text or BLANK


def change_note(label: str, old: object, new: object) -> str:
    """Port of VBA ChangeNote."""
    return f"{label} 原值 {show(old)}->{show(new)}"


def fit(text: str, max_length: int | None) -> str:
    """Cut `text` to a column's length. For updated_by / created_by, which
    are only 32 characters on some tables while a display name may have 50:
    without this, a long-named user could not save anything at all. (Excel
    does the same, see VBA UserMaxLen; change_log keeps the full name.)"""
    return text if max_length is None else text[:max_length]


def typed_text(new: str | None, stored: str | None) -> str | None:
    """What to store for a text box: trimmed, and None when blank -- but text
    that wasn't touched stays exactly as it is stored. Excel may have put it
    there with a stray space, and opening and saving the page must not turn
    that into an edit nobody made."""
    if (new or "") == (stored or ""):
        return stored
    return (new or "").strip() or None


def range_text(low: Decimal | None, high: Decimal | None) -> str:
    """Port of VBA FormatRange, and the same as the page's rangeText()."""
    if low is not None and high is not None:
        return plain_number(low) if low == high else f"{plain_number(low)}-{plain_number(high)}"
    if high is not None:
        return f"≤{plain_number(high)}"
    if low is not None:
        return f"≥{plain_number(low)}"
    return ""
