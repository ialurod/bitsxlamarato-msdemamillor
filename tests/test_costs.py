"""Tests for the hidden-cost module."""

from datetime import date, timedelta

import pytest

from src import costs
from src.costs_demo import demo_expenses, load_demo_data
from src.db import init_db

TODAY = date(2026, 12, 12)
UNITS = costs.DEFAULT_CATEGORIES

EXPENSES = [
    {"date": "2026-09-01", "category": "Fisioteràpia i entrenament", "amount": 40.0, "note": ""},
    {"date": "2026-10-15", "category": "Desplaçaments", "amount": 25.0, "note": "taxi"},
    {"date": "2026-10-20", "category": "Cura informal", "amount": 6.0, "note": ""},
    {"date": "2026-11-30", "category": "Fisioteràpia i entrenament", "amount": 40.0, "note": ""},
]
WAITING_AID = {"name": "Dependència", "applied_date": "2026-10-01", "resolved_date": None}
RESOLVED_AID = {
    "name": "Discapacitat",
    "applied_date": "2026-06-01",
    "resolved_date": "2026-10-01",
}


@pytest.fixture
def db(tmp_path):
    """A fresh database with the shared tables and the cost tables."""
    path = tmp_path / "test.db"
    init_db(path)
    costs.init_costs_db(path)
    return path




def test_waiting_days_count_until_today_if_not_resolved():
    assert costs.waiting_days(WAITING_AID, TODAY) == 72


def test_waiting_days_count_until_resolution():
    assert costs.waiting_days(RESOLVED_AID, TODAY) == 122


def test_wait_level_uses_pla_cura_target_and_legal_limit():
    assert costs.wait_level(37) == "ok"
    assert costs.wait_level(60) == "ok"
    assert costs.wait_level(61) == "late"
    assert costs.wait_level(180) == "late"
    assert costs.wait_level(181) == "illegal"


def test_paid_while_waiting_counts_only_money_inside_the_wait():
    assert costs.paid_while_waiting(EXPENSES, WAITING_AID, TODAY, UNITS) == 65.0
    assert costs.paid_while_waiting(EXPENSES, RESOLVED_AID, TODAY, UNITS) == 40.0


def test_total_while_waiting_counts_each_expense_once():
    expenses = [
        {"date": "2026-10-01", "category": "Fisioteràpia i entrenament", "amount": 60.0, "note": ""},
        {"date": "2026-12-01", "category": "Fisioteràpia i entrenament", "amount": 30.0, "note": ""},
        {"date": "2026-06-01", "category": "Fisioteràpia i entrenament", "amount": 99.0, "note": ""},
        {"date": "2026-11-01", "category": "Cura informal", "amount": 10.0, "note": ""},  # hours
    ]
    # Both waits are open on 1 Dec; only the first one covers 1 Oct; nobody waits in June.
    aids = [
        {"applied_date": "2026-09-01", "resolved_date": None},
        {"applied_date": "2026-11-15", "resolved_date": None},
    ]
    assert costs.paid_while_waiting(expenses, aids[0], TODAY, UNITS) == 90.0
    assert costs.paid_while_waiting(expenses, aids[1], TODAY, UNITS) == 30.0
    # 60 + 30, not 60 + 30 + 30.
    assert costs.paid_while_waiting_any(expenses, aids, TODAY, UNITS) == 90.0
    assert costs.paid_while_waiting_any(expenses, [], TODAY, UNITS) == 0.0


def test_totals_keep_money_and_hours_apart():
    money, hours = costs.totals_by_category(EXPENSES, UNITS)
    assert money == {"Fisioteràpia i entrenament": 80.0, "Desplaçaments": 25.0}
    assert hours == {"Cura informal": 6.0}


def test_other_can_be_money_or_hours():
    expenses = [
        {"date": "2026-11-01", "category": "Altres (€)", "amount": 30.0, "note": ""},
        {"date": "2026-11-02", "category": "Altres (hores)", "amount": 4.0, "note": ""},
    ]
    money, hours = costs.totals_by_category(expenses, UNITS)
    assert money == {"Altres (€)": 30.0}
    assert hours == {"Altres (hores)": 4.0}
    assert costs.paid_while_waiting(expenses, WAITING_AID, TODAY, UNITS) == 30.0


def test_custom_category_uses_its_own_unit():
    units = {**UNITS, "Hores de feina perdudes": "h"}
    expenses = [{"date": "2026-11-01", "category": "Hores de feina perdudes", "amount": 8.0, "note": ""}]
    money, hours = costs.totals_by_category(expenses, units)
    assert money == {}
    assert hours == {"Hores de feina perdudes": 8.0}


def test_period_start():
    assert costs.period_start("Aquest mes", TODAY) == date(2026, 12, 1)
    assert costs.period_start("Últims 90 dies", TODAY) == date(2026, 9, 13)
    assert costs.period_start("Tot", TODAY) is None


def test_expenses_between_includes_both_ends():
    selected = costs.expenses_between(EXPENSES, date(2026, 10, 15), date(2026, 11, 30))
    assert [e["date"] for e in selected] == ["2026-10-15", "2026-10-20", "2026-11-30"]
    assert len(costs.expenses_between(EXPENSES, None, TODAY)) == 4


def test_frequent_other_notes_suggests_after_three_times():
    expenses = [
        {"date": "2026-11-01", "category": "Altres (€)", "amount": 35.0, "note": "Massatge"},
        {"date": "2026-11-08", "category": "Altres (€)", "amount": 35.0, "note": " massatge "},
        {"date": "2026-11-15", "category": "Altres (€)", "amount": 35.0, "note": "MASSATGE"},
        {"date": "2026-11-20", "category": "Altres (€)", "amount": 10.0, "note": "Farmàcia"},
        {"date": "2026-11-21", "category": "Altres (€)", "amount": 10.0, "note": "Farmàcia"},
    ]
    found = costs.frequent_other_notes(expenses, list(UNITS))
    assert found == [{"note": "Massatge", "unit": "€", "count": 3}]
    assert costs.frequent_other_notes(expenses, [*UNITS, "Massatge"]) == []


def test_header_helpers():
    old_wait = {"name": "A", "applied_date": "2026-01-01", "resolved_date": None, "review_date": None}
    new_wait = {"name": "B", "applied_date": "2026-11-01", "resolved_date": None, "review_date": "2027-03-01"}
    done = {"name": "C", "applied_date": "2025-01-01", "resolved_date": "2025-06-01", "review_date": "2027-01-15"}
    aids = [old_wait, new_wait, done]
    assert costs.longest_waiting_aid(aids, TODAY)["name"] == "A"
    assert costs.next_review(aids)["name"] == "C"
    assert costs.days_until("2027-01-15", TODAY) == 34
    assert costs.longest_waiting_aid([done], TODAY) is None
    assert [aid["name"] for aid in costs.waiting_aids(aids, TODAY)] == ["A", "B"]
    assert costs.waiting_aids([done], TODAY) == []


def test_add_months_handles_short_months():
    assert costs.add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert costs.add_months(date(2026, 11, 15), 6) == date(2027, 5, 15)


def test_suggested_review_date_follows_the_general_rule():
    resolved = date(2026, 3, 10)
    assert costs.suggested_review_date("Dependència", resolved) == date(2026, 9, 10)
    assert costs.suggested_review_date("Discapacitat", resolved) == date(2028, 3, 10)
    assert costs.suggested_review_date("Incapacitat permanent", resolved) is None
    assert costs.suggested_review_date("Dependència", None) is None




def test_init_costs_db_adds_defaults_once(db):
    costs.init_costs_db(db)
    names = [c["name"] for c in costs.list_categories(db)]
    assert names == list(costs.DEFAULT_CATEGORIES)


def test_create_and_hide_categories(db):
    costs.add_category("Psicologia", "€", db)
    costs.set_category_active("Desplaçaments", False, db)
    categories = {c["name"]: c for c in costs.list_categories(db)}
    assert categories["Psicologia"]["unit"] == "€"
    assert categories["Desplaçaments"]["active"] == 0
    costs.add_category("Desplaçaments", "€", db)
    assert {c["name"]: c for c in costs.list_categories(db)}["Desplaçaments"]["active"] == 1


def test_move_other_note_to_new_category(db):
    for _ in range(3):
        costs.add_expense(TODAY, "Altres (€)", 35.0, "Massatge", db_path=db)
    costs.add_expense(TODAY, "Altres (€)", 10.0, "Farmàcia", db_path=db)
    costs.add_category("Massatge", "€", db)
    costs.move_other_note_to_category("massatge", "Massatge", db)
    categories = [e["category"] for e in costs.list_expenses(db)]
    assert categories.count("Massatge") == 3
    assert categories.count("Altres (€)") == 1


def test_expenses_and_aids_are_saved_updated_and_deleted(db):
    costs.add_expense(date(2026, 12, 1), "Desplaçaments", 12.5, "taxi", db_path=db)
    costs.add_aid("Dependència", date(2026, 10, 1), db_path=db)

    expense = costs.list_expenses(db)[0]
    aid = costs.list_aids(db)[0]
    assert expense["amount"] == 12.5
    assert aid["resolved_date"] is None and aid["review_date"] is None

    costs.update_aid(aid["id"], date(2026, 12, 10), date(2028, 12, 10), 350.0, db)
    aid = costs.list_aids(db)[0]
    assert aid["resolved_date"] == "2026-12-10"
    assert aid["review_date"] == "2028-12-10"
    assert aid["amount_granted"] == 350.0

    costs.delete_expense(expense["id"], db)
    costs.delete_aid(aid["id"], db)
    assert costs.list_expenses(db) == [] and costs.list_aids(db) == []


def test_review_date_column_is_added_to_old_databases(tmp_path):
    path = tmp_path / "old.db"
    init_db(path)
    costs.init_costs_db(path)
    costs.add_aid("Dependència", date(2026, 10, 1), review_date=date(2027, 1, 1), db_path=path)
    assert costs.list_aids(path)[0]["review_date"] == "2027-01-01"




def test_demo_data_is_realistic(db):
    load_demo_data(TODAY, db)
    expenses = costs.list_expenses(db)
    units = costs.category_units(costs.list_categories(db))

    last_year = costs.expenses_between(expenses, TODAY - timedelta(days=330), TODAY)
    money, _ = costs.totals_by_category(last_year, units)
    per_month = sum(money.values()) / 11
    assert 600 <= per_month <= 1500

    dependency = next(a for a in costs.list_aids(db) if a["name"] == "Dependència")
    assert costs.wait_level(costs.waiting_days(dependency, TODAY)) == "illegal"
    # Two applications in progress, and a review that can be asked for soon.
    assert len(costs.waiting_aids(costs.list_aids(db), TODAY)) == 2
    review = costs.next_review(costs.list_aids(db))
    assert 0 < costs.days_until(review["review_date"], TODAY) <= 31

    assert costs.frequent_other_notes(expenses, list(units))[0]["note"] == "Massatge"


def test_demo_data_is_the_same_every_time():
    assert demo_expenses(TODAY) == demo_expenses(TODAY)
