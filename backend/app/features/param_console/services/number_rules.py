"""What a number box accepts, checked the same way and worded the same way in
all three editors."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.features.param_console.services.formatting import plain_number


def as_decimal(value: Decimal | float | int) -> Decimal:
    """Through str(): Decimal(0.1) would be 0.1000000000000000055…"""
    return value if isinstance(value, Decimal) else Decimal(str(value))


def decimals_of(d: Decimal) -> int:
    """How many decimals it takes to write `d`; trailing zeros don't count."""
    exponent = d.normalize().as_tuple().exponent
    return max(0, -exponent) if isinstance(exponent, int) else 0


@dataclass(frozen=True)
class NumberRule:
    low: Decimal | int | None = None
    high: Decimal | int | None = None
    # More decimals than the column stores would be rounded away by MySQL
    # without a word, and the change log would show a number that was never
    # stored.
    decimals: int | None = None
    required: bool = False

    def problem(self, value: Decimal | float | int | None) -> str | None:
        """What is wrong with `value`, worded to follow the field's name."""
        if value is None:
            return "不可空白" if self.required else None
        d = as_decimal(value)
        too_low = self.low is not None and d < self.low
        too_high = self.high is not None and d > self.high
        if too_low or too_high:
            if self.low is not None and self.high is not None and self.low >= 0:
                return f"必須介於 {plain_number(self.low)}–{plain_number(self.high)}"
            limit = self.low if too_low else self.high
            assert limit is not None
            return f"不可{'小於' if too_low else '大於'} {plain_number(limit)}"
        if self.decimals is not None and decimals_of(d) > self.decimals:
            return "必須是整數" if self.decimals == 0 else f"最多只能有 {self.decimals} 位小數"
        return None
