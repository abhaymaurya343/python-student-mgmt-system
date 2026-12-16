"""Database setup, connection management, and schema initialization for the Student Management System."""

from contextlib import contextmanager
import logging
from pathlib import Path
import sqlite3
from typing import Iterator, Union

# Always place students.db next to this module by default, regardless of cwd.
DEFAULT_DB_PATH = Path(__file__).resolve().parent / "students.db"

logger = logging.getLogger(__name__)

# SQLite DDL statements for the three relational tables.
_CREATE_STUDENTS_TABLE = """
CREATE TABLE IF NOT EXISTS students (
    student_id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    age INTEGER NOT NULL CHECK (age BETWEEN 15 AND 100),
    gender TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL,
    branch TEXT NOT NULL,
    semester INTEGER NOT NULL CHECK (semester BETWEEN 1 AND 10),
    admission_date TEXT NOT NULL
);
"""

_CREATE_ACADEMICS_TABLE = """
CREATE TABLE IF NOT EXISTS academics (
    record_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL,
    subject TEXT NOT NULL,
    marks REAL NOT NULL CHECK (marks >= 0 AND marks <= maximum_marks),
    maximum_marks REAL NOT NULL DEFAULT 100 CHECK (maximum_marks > 0),
    UNIQUE (student_id, subject),
    FOREIGN KEY (student_id)
        REFERENCES students (student_id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);
"""

_CREATE_ATTENDANCE_TABLE = """
CREATE TABLE IF NOT EXISTS attendance (
    attendance_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL,
    attendance_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Present', 'Absent')),
    UNIQUE (student_id, attendance_date),
    FOREIGN KEY (student_id)
        REFERENCES students (student_id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);
"""


def get_connection(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Open a SQLite connection with Row access and foreign key enforcement enabled."""
    target = str(db_path)
    if target != ":memory:":
        Path(target).parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    # SQLite disables foreign key constraints by default on every new connection.
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_connection(
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> Iterator[sqlite3.Connection]:
    """Provide a transactional SQLite connection that commits, rolls back, and closes cleanly."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("SQLite error during transaction: %s", exc)
        raise
    finally:
        conn.close()


def initialize_database(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """Create the students, academics, and attendance tables if they do not exist."""
    with db_connection(db_path) as conn:
        conn.execute(_CREATE_STUDENTS_TABLE)
        conn.execute(_CREATE_ACADEMICS_TABLE)
        conn.execute(_CREATE_ATTENDANCE_TABLE)
    logger.info("Database initialized at %s", db_path)


def get_database_info(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> dict:
    """Return existing user table names and foreign key enforcement status."""
    with db_connection(db_path) as conn:
        tables = [
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
                "ORDER BY name;"
            ).fetchall()
        ]
        fk_status = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
    return {"tables": tables, "foreign_keys_enabled": bool(fk_status)}


if __name__ == "__main__":
    initialize_database()
    info = get_database_info()
    print(f"Database ready at: {DEFAULT_DB_PATH}")
    print(f"Tables created: {info['tables']}")
    print(f"Foreign keys enabled: {info['foreign_keys_enabled']}")
