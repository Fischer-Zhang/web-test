"""Small cross-cutting constants shared by several services/routes."""

# All param_store tables this app manages (everything in
# db/schema_reference.sql except the console_modules/console_grids/
# console_fields config tables, change_log itself, and the `test` table,
# which is explicitly out of scope -- see db/business-rules.md).
#
# Used to filter change_log by "tables this app's dashboard/change-log pages
# care about". VBA's equivalent (Reg_LogTablesSql()) builds this list from
# console_modules.log_tables at runtime; we don't have that table's actual
# row data yet (see the plan's remaining "待確認事項"), so this is a
# hand-maintained stand-in -- revisit once it's confirmed.
APP_MANAGED_TABLES: tuple[str, ...] = (
    "steel_grades",
    "steel_compositions",
    "steel_annealing",
    "tolerance_segments",
    "tolerance_values",
    "anneal_preset_custom",
    "preset_bar_form",
    "preset_coil_form",
    "preset_packing_methods",
    "preset_basic_values",
    "corner_radius",
    "prop_items",
)

# Login throttling (app/services/login_guard.py): lock an account out
# for LOGIN_LOCKOUT_MINUTES once it has MAX_FAILED_LOGIN_ATTEMPTS consecutive
# wrong-password attempts in a row. A correct login (or the lockout window
# simply elapsing) resets the count to 0.
MAX_FAILED_LOGIN_ATTEMPTS = 5
LOGIN_LOCKOUT_MINUTES = 15

MIN_PASSWORD_LENGTH = 8
