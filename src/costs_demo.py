"""Synthetic demo patient for the 'Costos ocults' tab. Never real patient data.

Amounts are in the range the organisers give: families pay 7,000-18,000 € a year,
roughly 600-1,500 € a month.
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from pathlib import Path

from src.costs import add_category, add_months, suggested_review_date
from src.db import DEFAULT_DB_PATH, get_connection

DEMO_DAYS = 340


def demo_expenses(today: date, days: int = DEMO_DAYS, seed: int = 42) -> list[tuple]:
    """List of (date, category, amount, note). Same seed -> same data every time."""
    rng = random.Random(seed)
    start = today - timedelta(days=days)
    rows = []

    for offset in range(days + 1):
        day = start + timedelta(days=offset)
        if day.weekday() in (0, 3):
            rows.append((day, "Fisioteràpia i entrenament", 40.0, "Sessió de fisio"))
        if day.weekday() == 2 and offset % 14 < 7:
            rows.append((day, "Psicologia", 50.0, ""))
        if rng.random() < 0.12:
            rows.append((day, "Desplaçaments", float(rng.randint(12, 25)), "Taxi (no podia conduir)"))
        if rng.random() < 0.15:
            rows.append((day, "Desplaçaments", 8.0, "Benzina i pàrquing de l'hospital"))
        care_hours = rng.choice([0, 1, 2, 2, 3])
        if care_hours:
            rows.append((day, "Cura informal", float(care_hours), "Hores de la família"))

    rows.append((start + timedelta(days=100), "Altres (hores)", 3.0, "Tràmits de l'ajut"))
    rows.append((start + timedelta(days=180), "Altres (hores)", 2.0, "Tràmits de l'ajut"))

    rows.append((start + timedelta(days=20), "Adaptacions i material", 450.0, "Barres i cadira de dutxa"))
    rows.append((start + timedelta(days=150), "Adaptacions i material", 890.0, "Cadira de rodes lleugera"))
    rows.append((start + timedelta(days=200), "Adaptacions i material", 120.0, "Armilla refrigerant"))

    for month in (1, 2, 3):
        rows.append((today - timedelta(days=30 * month), "Altres (€)", 35.0, "Massatge"))

    return rows


def load_demo_data(today: date, db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Replace all expenses and aids with the demo patient."""
    add_category("Psicologia", "€", db_path)

    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM expenses")
        conn.execute("DELETE FROM aid_applications")
        for day, category, amount, note in demo_expenses(today):
            conn.execute(
                "INSERT INTO expenses (date, category, amount, note) VALUES (?, ?, ?, ?)",
                (day.isoformat(), category, amount, note),
            )

        # Two applications still waiting: one far past the legal limit (red)
        # and a recent one (green), so the header shows more than one.
        for name, days_ago in (("Dependència", 230), ("Incapacitat permanent", 45)):
            conn.execute(
                "INSERT INTO aid_applications (name, applied_date, resolved_date, amount_granted) "
                "VALUES (?, ?, NULL, 0)",
                (name, (today - timedelta(days=days_ago)).isoformat()),
            )
        # Disability granted 23 months ago: the review (every 24 months)
        # can be asked for in about a month.
        resolved = add_months(today, -23)
        conn.execute(
            "INSERT INTO aid_applications "
            "(name, applied_date, resolved_date, amount_granted, review_date) "
            "VALUES (?, ?, ?, 0, ?)",
            (
                "Discapacitat",
                (resolved - timedelta(days=130)).isoformat(),
                resolved.isoformat(),
                suggested_review_date("Discapacitat", resolved).isoformat(),
            ),
        )
        conn.commit()
