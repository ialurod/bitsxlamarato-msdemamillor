"""Hidden-cost module: cost categories, expenses, aid applications and money paid while waiting."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from pathlib import Path

from src.db import DEFAULT_DB_PATH, get_connection

DEFAULT_CATEGORIES = {
    "Fisioteràpia i entrenament": "€",
    "Desplaçaments": "€",
    "Adaptacions i material": "€",
    "Cura informal": "h",
    "Altres (€)": "€",
    "Altres (hores)": "h",
}
OTHER_CATEGORIES = ("Altres (€)", "Altres (hores)")
SUGGEST_AFTER = 3

LEGAL_MAX_DAYS = 180
PLA_CURA_TARGET_DAYS = 60
DEFAULT_HOURLY_RATE = 11.43

AID_TYPES = ("Dependència", "Discapacitat", "Incapacitat permanent", "Altre")
REVIEW_MONTHS = {"Dependència": 6, "Discapacitat": 24}

PERIODS = ("Aquest mes", "Últims 90 dies", "Tot")

COSTS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS cost_categories (
    name TEXT PRIMARY KEY,
    unit TEXT NOT NULL CHECK (unit IN ('€', 'h')),
    is_default INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1
);
"""


def init_costs_db(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Create cost_categories, add the default categories and the review_date column.

    Call it after init_db(). Safe to call many times.
    """
    with get_connection(db_path) as conn:
        conn.executescript(COSTS_SCHEMA_SQL)
        for name, unit in DEFAULT_CATEGORIES.items():
            conn.execute(
                "INSERT OR IGNORE INTO cost_categories (name, unit, is_default) "
                "VALUES (?, ?, 1)",
                (name, unit),
            )
        columns = [row["name"] for row in conn.execute("PRAGMA table_info(aid_applications)")]
        if "review_date" not in columns:
            conn.execute("ALTER TABLE aid_applications ADD COLUMN review_date TEXT")
        conn.commit()




def list_categories(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict]:
    """All categories (shown and hidden), defaults first."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM cost_categories ORDER BY is_default DESC, rowid"
        ).fetchall()
    return [dict(row) for row in rows]


def add_category(name: str, unit: str, db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Create a category. If it already exists (maybe hidden), just show it again."""
    with get_connection(db_path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO cost_categories (name, unit) VALUES (?, ?)", (name, unit)
        )
        conn.execute("UPDATE cost_categories SET active = 1 WHERE name = ?", (name,))
        conn.commit()


def set_category_active(
    name: str, active: bool, db_path: Path | str = DEFAULT_DB_PATH
) -> None:
    """Show (active=True) or hide (active=False) a category. Hiding never deletes expenses."""
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE cost_categories SET active = ? WHERE name = ?", (int(active), name)
        )
        conn.commit()




def add_expense(
    day: date,
    category: str,
    amount: float,
    note: str = "",
    db_path: Path | str = DEFAULT_DB_PATH,
) -> None:
    """Save one expense (amount is € or hours, depending on the category)."""
    with get_connection(db_path) as conn:
        conn.execute(
            "INSERT INTO expenses (date, category, amount, note) VALUES (?, ?, ?, ?)",
            (day.isoformat(), category, amount, note),
        )
        conn.commit()


def list_expenses(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict]:
    """All expenses, oldest first."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM expenses ORDER BY date, id").fetchall()
    return [dict(row) for row in rows]


def delete_expense(expense_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
        conn.commit()


def move_other_note_to_category(
    note: str, category: str, db_path: Path | str = DEFAULT_DB_PATH
) -> None:
    """Move every 'Altres' expense with this note into `category`."""
    wanted = normalize_note(note)
    ids = [
        expense["id"]
        for expense in list_expenses(db_path)
        if expense["category"] in OTHER_CATEGORIES
        and normalize_note(expense["note"]) == wanted
    ]
    with get_connection(db_path) as conn:
        for expense_id in ids:
            conn.execute(
                "UPDATE expenses SET category = ? WHERE id = ?", (category, expense_id)
            )
        conn.commit()




def add_aid(
    name: str,
    applied: date,
    resolved: date | None = None,
    amount_granted: float = 0.0,
    review_date: date | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> None:
    """Save one aid application. resolved is None while still waiting."""
    with get_connection(db_path) as conn:
        conn.execute(
            "INSERT INTO aid_applications "
            "(name, applied_date, resolved_date, amount_granted, review_date) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                name,
                applied.isoformat(),
                resolved.isoformat() if resolved else None,
                amount_granted,
                review_date.isoformat() if review_date else None,
            ),
        )
        conn.commit()


def list_aids(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict]:
    """All aid applications, oldest first."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM aid_applications ORDER BY applied_date"
        ).fetchall()
    return [dict(row) for row in rows]


def update_aid(
    aid_id: int,
    resolved: date | None,
    review_date: date | None,
    amount_granted: float = 0.0,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> None:
    """Save the resolution of an aid: date, review date and monthly amount granted."""
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE aid_applications "
            "SET resolved_date = ?, review_date = ?, amount_granted = ? WHERE id = ?",
            (
                resolved.isoformat() if resolved else None,
                review_date.isoformat() if review_date else None,
                amount_granted,
                aid_id,
            ),
        )
        conn.commit()


def delete_aid(aid_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM aid_applications WHERE id = ?", (aid_id,))
        conn.commit()




def category_units(categories: list[dict]) -> dict:
    """{category name: unit} for every category, shown or hidden."""
    return {category["name"]: category["unit"] for category in categories}


def unit_of(category: str, units: dict) -> str:
    """Unit of a category. Unknown categories count as money."""
    return units.get(category, "€")


def waiting_days(aid: dict, today: date) -> int:
    """Days from applying until the resolution (or until today, if still waiting)."""
    start = date.fromisoformat(aid["applied_date"])
    if aid["resolved_date"]:
        end = date.fromisoformat(aid["resolved_date"])
    else:
        end = today
    return (end - start).days


def wait_level(days: int) -> str:
    """Classify a wait: 'ok' (within Pla Cura target), 'late' (over target) or 'illegal' (over the law)."""
    if days > LEGAL_MAX_DAYS:
        return "illegal"
    if days > PLA_CURA_TARGET_DAYS:
        return "late"
    return "ok"


def paid_while_waiting(
    expenses: list[dict], aid: dict, today: date, units: dict
) -> float:
    """Money (€ only, not hours) spent between applying and the resolution (or today)."""
    start = date.fromisoformat(aid["applied_date"])
    if aid["resolved_date"]:
        end = date.fromisoformat(aid["resolved_date"])
    else:
        end = today

    total = 0.0
    for expense in expenses:
        is_money = unit_of(expense["category"], units) == "€"
        day = date.fromisoformat(expense["date"])
        if is_money and start <= day <= end:
            total += expense["amount"]
    return total


def paid_while_waiting_any(
    expenses: list[dict], aids: list[dict], today: date, units: dict
) -> float:
    """Money (€) spent while waiting for at least one aid.

    Each expense counts once, even if it falls inside the waits of several
    aids at the same time (paid_while_waiting would count it in each one).
    """
    periods = []
    for aid in aids:
        start = date.fromisoformat(aid["applied_date"])
        end = date.fromisoformat(aid["resolved_date"]) if aid["resolved_date"] else today
        periods.append((start, end))

    total = 0.0
    for expense in expenses:
        if unit_of(expense["category"], units) != "€":
            continue
        day = date.fromisoformat(expense["date"])
        # any() stops at the first wait that contains the day: added once.
        if any(start <= day <= end for start, end in periods):
            total += expense["amount"]
    return total


def totals_by_category(expenses: list[dict], units: dict) -> tuple[dict, dict]:
    """Add up amounts per category, keeping money (€) and time (h) apart."""
    money = {}
    hours = {}
    for expense in expenses:
        category = expense["category"]
        if unit_of(category, units) == "€":
            money[category] = money.get(category, 0) + expense["amount"]
        else:
            hours[category] = hours.get(category, 0) + expense["amount"]
    return money, hours


def period_start(period: str, today: date) -> date | None:
    """First day of the chosen period. None means 'since the beginning'."""
    if period == "Aquest mes":
        return today.replace(day=1)
    if period == "Últims 90 dies":
        return today - timedelta(days=90)
    return None


def expenses_between(expenses: list[dict], start: date | None, end: date) -> list[dict]:
    """Expenses from `start` (or the beginning, if None) to `end`, both included."""
    selected = []
    for expense in expenses:
        day = date.fromisoformat(expense["date"])
        if (start is None or day >= start) and day <= end:
            selected.append(expense)
    return selected


def normalize_note(note: str | None) -> str:
    """'  Massatge ' and 'massatge' count as the same note."""
    return " ".join((note or "").split()).lower()


def frequent_other_notes(
    expenses: list[dict], existing_names: list[str], min_count: int = SUGGEST_AFTER
) -> list[dict]:
    """Notes repeated in 'Altres' at least `min_count` times: candidates for a new category.

    Returns [{"note": "Massatge", "unit": "€", "count": 3}, ...].
    """
    existing = {name.lower() for name in existing_names}
    found = {}
    for expense in expenses:
        if expense["category"] not in OTHER_CATEGORIES:
            continue
        key = normalize_note(expense["note"])
        if not key or key in existing:
            continue
        if key not in found:
            found[key] = {
                "note": expense["note"].strip(),
                "unit": DEFAULT_CATEGORIES[expense["category"]],
                "count": 0,
            }
        found[key]["count"] += 1
    return [item for item in found.values() if item["count"] >= min_count]


def longest_waiting_aid(aids: list[dict], today: date) -> dict | None:
    """The unresolved aid that has been waiting the longest (None if all are resolved)."""
    waiting = [aid for aid in aids if not aid["resolved_date"]]
    if not waiting:
        return None
    return max(waiting, key=lambda aid: waiting_days(aid, today))


def waiting_aids(aids: list[dict], today: date) -> list[dict]:
    """All unresolved aids, the one waiting the longest first."""
    waiting = [aid for aid in aids if not aid["resolved_date"]]
    return sorted(waiting, key=lambda aid: waiting_days(aid, today), reverse=True)


def next_review(aids: list[dict]) -> dict | None:
    """The aid with the earliest review date (None if no aid has one)."""
    with_review = [aid for aid in aids if aid.get("review_date")]
    if not with_review:
        return None
    return min(with_review, key=lambda aid: aid["review_date"])


def add_months(day: date, months: int) -> date:
    """Same day `months` later. 31 Jan + 1 month -> 28 Feb (last day of the month)."""
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


def suggested_review_date(aid_name: str, resolved: date | None) -> date | None:
    """When you can ask for a review, by the general rule. None if there is no fixed rule."""
    months = REVIEW_MONTHS.get(aid_name)
    if resolved is None or months is None:
        return None
    return add_months(resolved, months)


def days_until(day_text: str, today: date) -> int:
    """Days from today until `day_text` (negative if it is already past)."""
    return (date.fromisoformat(day_text) - today).days
