"""性質項目 is the one generic grid whose rows form a tree: 上層代碼 names
another row of the same table. The database has no foreign key on it, and
Excel only fills the columns in for you -- nothing stops a row that points
nowhere, or a whole branch that keeps being used below an item that no longer
is.

Which columns make the tree is written down here, per table, for the same
reason as in ranges.py: console_fields has no way to say it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.features.param_console.services.grid_engine.config import GridSpec
from app.features.param_console.services.grid_engine.logic import ACTIVE_COLUMN, cell_text, is_active


@dataclass(frozen=True)
class TreeRule:
    code: str
    parent: str
    level: str
    name: str
    # The same all the way down a branch.
    inherited: tuple[str, ...]


TREE_RULES: dict[str, TreeRule] = {
    "prop_items": TreeRule(
        code="item_code",
        parent="parent_code",
        level="level_no",
        name="item_name",
        inherited=("attr_name", "type_name"),
    ),
}

_LISTED_CHILDREN = 3

# (columns involved, message)
Problem = tuple[tuple[str, ...], str]


def tree_rule_for(spec: GridSpec) -> TreeRule | None:
    rule = TREE_RULES.get(spec.table_name)
    if rule is None:
        return None
    needed = (rule.code, rule.parent, rule.level, rule.name, ACTIVE_COLUMN, *rule.inherited)
    return rule if all(spec.field_named(c) is not None for c in needed) else None


def tree_problems(
    db: Session, spec: GridSpec, rule: TreeRule, values: Mapping[str, Any], *, is_new: bool
) -> list[Problem]:
    """What is wrong with the place of the (already written) row `values`.
    Reads with locks: someone else may be adding a child to the very item
    that is being switched off here.

    Where a row hangs can only be filled in when it is added, so that is the
    only time 層級, 屬性 and 類型 are looked at. Complaining about them when
    an old row is switched on again would leave no way to ever do it."""
    active = is_active(values)
    problems = [] if active else _children_problems(db, spec, rule, values)
    if active or is_new:
        problems += _parent_problems(db, spec, rule, values, is_new=is_new)
    return problems


def _children_problems(
    db: Session, spec: GridSpec, rule: TreeRule, values: Mapping[str, Any]
) -> list[Problem]:
    children = db.execute(
        text(
            f"SELECT `{rule.code}`, `{rule.name}` FROM `{spec.table_name}` "
            f"WHERE `{rule.parent}` = :code AND `{ACTIVE_COLUMN}` = 1 ORDER BY `{rule.code}` FOR UPDATE"
        ),
        {"code": cell_text(values.get(rule.code))},
    ).all()
    if not children:
        return []
    names = "、".join(f"{code} {name}" for code, name in children[:_LISTED_CHILDREN])
    if len(children) > _LISTED_CHILDREN:
        names += "…"
    return [((ACTIVE_COLUMN,), f"底下還有 {len(children)} 個啟用中的項目（{names}），要一起停用")]


def _parent_problems(
    db: Session, spec: GridSpec, rule: TreeRule, values: Mapping[str, Any], *, is_new: bool
) -> list[Problem]:
    labels = spec.labels
    level = cell_text(values.get(rule.level))
    parent_code = cell_text(values.get(rule.parent))
    if not parent_code:
        if is_new and level != "1":
            message = f"沒有填「{labels[rule.parent]}」的話，{labels[rule.level]}必須是 1"
            return [((rule.level, rule.parent), message)]
        return []
    if parent_code == cell_text(values.get(rule.code)):
        return [((rule.parent,), f"「{labels[rule.parent]}」不可以是自己")]

    columns = (rule.code, rule.name, rule.level, *rule.inherited, ACTIVE_COLUMN)
    parent = (
        db.execute(
            text(
                f"SELECT {', '.join(f'`{c}`' for c in columns)} FROM `{spec.table_name}` "
                f"WHERE `{rule.code}` = :code FOR UPDATE"
            ),
            {"code": parent_code},
        )
        .mappings()
        .first()
    )
    if parent is None:
        return [((rule.parent,), f"找不到上層「{parent_code}」")]
    if parent[rule.code] != parent_code:
        # MySQL finds "RO-01" when asked for "ro-01"; nothing else does.
        return [((rule.parent,), f"「{labels[rule.parent]}」要寫成「{parent[rule.code]}」（大小寫要相同）")]

    problems: list[Problem] = []
    parent_name = f"{parent_code} {parent[rule.name]}"
    if is_active(values) and not parent[ACTIVE_COLUMN]:
        problems.append(((ACTIVE_COLUMN,), f"上層「{parent_name}」是停用狀態，要一起啟用"))
    if is_new:
        expected = int(parent[rule.level]) + 1
        if level != str(expected):
            problems.append(
                (
                    (rule.level,),
                    f"上層「{parent_name}」是第 {expected - 1} 層，{labels[rule.level]}必須是 {expected}",
                )
            )
        for column in rule.inherited:
            if cell_text(values.get(column)) != parent[column]:
                problems.append(
                    ((column,), f"「{labels[column]}」必須和上層「{parent_name}」一樣是「{parent[column]}」")
                )
    return problems
