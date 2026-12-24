"""Keyword search with LIKE."""

from __future__ import annotations


def escape_like(text: str) -> str:
    """The characters LIKE takes for wildcards, taken literally: looking for
    "50%" or "A_1" must not find everything."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def match_all_words(expression: str, keyword: str, params: dict[str, object]) -> list[str]:
    """One SQL condition per word of `keyword`, all of which have to be found
    somewhere in `expression`; adds what they compare with to `params`."""
    conditions = []
    for i, word in enumerate(keyword.split()):
        params[f"word{i}"] = f"%{escape_like(word)}%"
        conditions.append(f"{expression} LIKE :word{i}")
    return conditions
