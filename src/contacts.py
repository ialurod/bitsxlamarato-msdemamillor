"""Contacts of the person's care team (neurologist, physio, nurse...).

Same idea as the costs module: database functions here, the screen in
src/ui/contacts.py. The table itself is in db.py, so "delete all my data"
also deletes these contacts.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from src.db import DEFAULT_DB_PATH, get_connection

PROFESSIONALS_SCHEMA = """
CREATE TABLE IF NOT EXISTS professionals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    role TEXT NOT NULL,
    phone TEXT DEFAULT '',
    email TEXT DEFAULT '',
    place TEXT DEFAULT '',
    notes TEXT DEFAULT ''
);
"""


def init_contacts_db(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute(PROFESSIONALS_SCHEMA)
        conn.commit()

ROLES = (
    "Neuròleg/oga",
    "Fisioterapeuta",
    "Infermer/a d'EM",
    "Metge/ssa de família",
    "Psicòleg/oga",
    "Treballador/a social",
    "Altre",
)

# One icon per role, so the list is easy to scan.
ROLE_ICONS = {
    "Neuròleg/oga": "🧠",
    "Fisioterapeuta": "🏃",
    "Infermer/a d'EM": "💉",
    "Metge/ssa de família": "🩺",
    "Psicòleg/oga": "💬",
    "Treballador/a social": "🤝",
}


def add_professional(
    name: str,
    role: str,
    phone: str = "",
    email: str = "",
    place: str = "",
    notes: str = "",
    db_path: Path | str = DEFAULT_DB_PATH,
) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            "INSERT INTO professionals (name, role, phone, email, place, notes) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (name.strip(), role, phone.strip(), email.strip(), place.strip(), notes.strip()),
        )
        conn.commit()


def update_professional(
    professional_id: int,
    name: str,
    role: str,
    phone: str = "",
    email: str = "",
    place: str = "",
    notes: str = "",
    db_path: Path | str = DEFAULT_DB_PATH,
) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE professionals "
            "SET name = ?, role = ?, phone = ?, email = ?, place = ?, notes = ? WHERE id = ?",
            (
                name.strip(),
                role,
                phone.strip(),
                email.strip(),
                place.strip(),
                notes.strip(),
                professional_id,
            ),
        )
        conn.commit()


def delete_professional(professional_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM professionals WHERE id = ?", (professional_id,))
        conn.commit()


def list_professionals(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict]:
    """Ordered by role (the order of ROLES), then by name."""
    with get_connection(db_path) as conn:
        try:
            rows = [dict(row) for row in conn.execute("SELECT * FROM professionals")]
        except sqlite3.OperationalError:
            conn.execute(PROFESSIONALS_SCHEMA)
            conn.commit()
            rows = []
    return sorted(rows, key=role_order)


def role_order(professional: dict) -> tuple:
    """Neurologist first, then physio... and 'Altre' (or unknown roles) at the end."""
    role = professional["role"]
    position = ROLES.index(role) if role in ROLES else len(ROLES)
    return (position, professional["name"].lower())


def add_demo_clinical_team(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """For the demo: a made-up neurologist and MS nurse, so the clinician
    alert has someone to show. Only added if that role is not saved yet,
    so the person's own contacts are never replaced or duplicated."""
    saved_roles = {professional["role"] for professional in list_professionals(db_path)}
    if "Neuròleg/oga" not in saved_roles:
        add_professional(
            "Dra. Marta Puig (exemple)", "Neuròleg/oga", "93 000 00 00",
            "neurologia@example.org", "Unitat d'EM", db_path=db_path,
        )
    if "Infermer/a d'EM" not in saved_roles:
        add_professional(
            "Laura Ferrer (exemple)", "Infermer/a d'EM", "93 000 00 01",
            "infermeria@example.org", "Unitat d'EM", db_path=db_path,
        )


def phone_link(phone: str) -> str:
    """'93 123 45 67' -> 'tel:931234567', so tapping it on a phone starts a call."""
    digits = "".join(char for char in phone if char.isdigit() or char == "+")
    return f"tel:{digits}"
