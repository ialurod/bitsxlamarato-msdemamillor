"""Esquema SQLite xifrat (AES via Fernet en disc, SQLite en memòria) per a Demà, millor."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from cryptography.fernet import Fernet

DEFAULT_DB_PATH = Path("data/app.db")
_KEY_ENV_VAR = "DEMA_MILLOR_DB_KEY"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS daily_logs (
    date TEXT PRIMARY KEY,
    wellbeing REAL NOT NULL,
    fatigue REAL NOT NULL,
    sleep_hours REAL NOT NULL,
    stress REAL NOT NULL,
    exercise REAL NOT NULL,
    inflammatory_food INTEGER,
    predicted_score REAL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS weather_cache (
    date TEXT PRIMARY KEY,
    temp_max REAL NOT NULL,
    temp_jump REAL NOT NULL,
    humidity REAL NOT NULL,
    pressure REAL NOT NULL,
    is_forecast INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS model_state (
    id INTEGER PRIMARY KEY,
    feature_names_json TEXT NOT NULL,
    mean_json TEXT NOT NULL,
    cov_json TEXT NOT NULL,
    n_updates INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS consent (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    log_symptoms INTEGER NOT NULL DEFAULT 0,
    auto_weather INTEGER NOT NULL DEFAULT 0,
    research_sharing INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    category TEXT NOT NULL,
    amount REAL NOT NULL,
    note TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS aid_applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    applied_date TEXT NOT NULL,
    resolved_date TEXT,
    amount_granted REAL DEFAULT 0.0
);

CREATE TABLE IF NOT EXISTS professionals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    role TEXT NOT NULL,
    phone TEXT DEFAULT '',
    email TEXT DEFAULT '',
    place TEXT DEFAULT '',
    notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS predictions (
    target_date TEXT PRIMARY KEY,
    source_date TEXT NOT NULL,
    features_json TEXT NOT NULL,
    predicted_score REAL NOT NULL,
    lower_bound REAL NOT NULL,
    upper_bound REAL NOT NULL,
    contributions_json TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def _encrypted_path(db_path: Path) -> Path:
    return db_path.with_suffix(db_path.suffix + ".enc")


def _load_or_create_fernet(db_path: Path) -> Fernet:
    env_key = os.environ.get(_KEY_ENV_VAR)
    if env_key:
        return Fernet(env_key.encode("utf-8"))

    key_path = db_path.parent / ".db.key"
    if key_path.exists():
        key = key_path.read_bytes().strip()
    else:
        key = Fernet.generate_key()
        key_path.write_bytes(key)
        try:
            os.chmod(key_path, 0o600)
        except OSError:
            pass
    return Fernet(key)


class _EncryptedConnection(sqlite3.Connection):
    """Connexió SQLite en memòria que xifra i desa a disc en cada commit()."""

    _enc_path: Path
    _fernet: Fernet
    _loaded: bytes  # the database as it was when this connection read it

    def _flush_encrypted(self, force: bool = False) -> None:
        raw = self.serialize()
        # Only write if this connection changed something. Otherwise a
        # connection that only read would save its old copy over newer
        # changes made by another session meanwhile (several people use the
        # app at once on Streamlit Cloud), and tables or data would vanish.
        if raw == self._loaded and not force:
            return
        token = self._fernet.encrypt(raw)
        tmp = self._enc_path.with_suffix(self._enc_path.suffix + ".tmp")
        tmp.write_bytes(token)
        os.replace(tmp, self._enc_path)
        self._loaded = raw

    def commit(self) -> None:
        super().commit()
        self._flush_encrypted()

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        super().__exit__(exc_type, exc_val, exc_tb)
        if exc_type is None:
            self._flush_encrypted()


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Obre una connexió SQLite en memòria desxifrant el fitxer .enc en disc."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    enc_path = _encrypted_path(path)
    fernet = _load_or_create_fernet(path)

    conn = sqlite3.connect(":memory:", factory=_EncryptedConnection)
    conn._enc_path = enc_path
    conn._fernet = fernet
    conn.row_factory = sqlite3.Row

    if enc_path.exists():
        plaintext = fernet.decrypt(enc_path.read_bytes())
        conn.deserialize(plaintext)
    elif path.exists():
        legacy = sqlite3.connect(path)
        try:
            raw = legacy.serialize()
        finally:
            legacy.close()
        conn.deserialize(raw)
        conn._loaded = conn.serialize()
        conn._flush_encrypted(force=True)  # first encrypted copy of the old file
        path.unlink(missing_ok=True)

    conn._loaded = conn.serialize()
    return conn


def init_db(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Crea totes les taules si no existeixen i inicialitza la configuració de consentiment per defecte."""
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(predictions)"
            )
        }
        if "contributions_json" not in columns:
            conn.execute(
                """
                ALTER TABLE predictions
                ADD COLUMN contributions_json TEXT
                """
            )
        conn.execute("INSERT OR IGNORE INTO consent (id) VALUES (1)")
        conn.commit()


def reset_db(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    """Elimina tots els registres d'usuari i del model tot mantenint l'esquema intacte."""
    with get_connection(db_path) as conn:
        for table in (
            "daily_logs",
            "weather_cache",
            "model_state",
            "expenses",
            "aid_applications",
            "predictions",
            "professionals",
        ):
            conn.execute(f"DELETE FROM {table}")
        conn.execute(
            """
            UPDATE consent
            SET log_symptoms = 0,
                auto_weather = 0,
                research_sharing = 0,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = 1
            """
        )
        conn.commit()