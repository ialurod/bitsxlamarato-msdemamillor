import pytest

from src import contacts
from src.db import init_db, reset_db


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "test.db"
    init_db(path)
    return path


def test_add_edit_and_delete_a_professional(db):
    contacts.add_professional("Dra. Puig", "Neuròleg/oga", "93 123 45 67", "puig@hospital.cat", db_path=db)
    saved = contacts.list_professionals(db)[0]
    assert saved["name"] == "Dra. Puig"
    assert saved["email"] == "puig@hospital.cat"

    contacts.update_professional(saved["id"], "Dra. Marta Puig", "Neuròleg/oga", notes="Dimarts", db_path=db)
    saved = contacts.list_professionals(db)[0]
    assert saved["name"] == "Dra. Marta Puig"
    assert saved["notes"] == "Dimarts"
    assert saved["phone"] == ""  # the edit form sends every field

    contacts.delete_professional(saved["id"], db)
    assert contacts.list_professionals(db) == []


def test_list_is_ordered_by_role_then_name(db):
    contacts.add_professional("Zoe", "Fisioterapeuta", db_path=db)
    contacts.add_professional("Logopeda Anna", "Logopeda", db_path=db)  # custom role -> last
    contacts.add_professional("Bernat", "Neuròleg/oga", db_path=db)
    contacts.add_professional("Aina", "Fisioterapeuta", db_path=db)
    names = [p["name"] for p in contacts.list_professionals(db)]
    assert names == ["Bernat", "Aina", "Zoe", "Logopeda Anna"]


def test_phone_link_keeps_only_digits_and_plus():
    assert contacts.phone_link("93 123 45 67") == "tel:931234567"
    assert contacts.phone_link("+34 600-11-22-33") == "tel:+34600112233"


def test_demo_clinical_team_never_replaces_or_duplicates(db):
    contacts.add_professional("Dr. Real", "Neuròleg/oga", db_path=db)
    contacts.add_demo_clinical_team(db)
    contacts.add_demo_clinical_team(db)  # loading the demo twice adds nothing new
    roles = [(p["name"], p["role"]) for p in contacts.list_professionals(db)]
    assert roles == [("Dr. Real", "Neuròleg/oga"), ("Laura Ferrer (exemple)", "Infermer/a d'EM")]


def test_demo_last_days_are_bad_enough_for_the_alert():
    from src.demo import BAD_DAYS, make_last_days_bad

    records = [{"date": f"2026-12-{day:02d}", "wellbeing": 7.0} for day in range(1, 11)]
    changed = make_last_days_bad(records)
    assert [r["wellbeing"] for r in changed[-3:]] == [d["wellbeing"] for d in BAD_DAYS]
    assert all(r["wellbeing"] <= 3.5 for r in changed[-3:])
    assert changed[:-3] == records[:-3]  # earlier days and all dates untouched
    assert records[-1]["wellbeing"] == 7.0  # the original list is not changed


def test_delete_all_my_data_also_deletes_contacts(db):
    contacts.add_professional("Dra. Puig", "Neuròleg/oga", db_path=db)
    reset_db(db)
    assert contacts.list_professionals(db) == []
