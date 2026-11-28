"""
database.py – SQLite setup for AI StudyMate
===========================================

Everything database-related lives here so app.py stays readable:
  * the SQL schema (5 related tables),
  * get_db()      -> one connection per request,
  * close_db()    -> closes the connection when the request ends,
  * init_db()     -> creates the tables on first run.

Relationships (see the ER diagram in README.md):
  users 1 ── N notes
  users 1 ── N quizzes 1 ── N quiz_results
  users 1 ── N study_tasks

All queries in app.py use "?" placeholders (parameterised queries) so the
project is protected against SQL injection.
"""

import sqlite3
from pathlib import Path

from flask import g

# database.db sits next to app.py, as required by the project structure.
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "database.db"

# --------------------------------------------------------------------------
# Schema – "IF NOT EXISTS" makes this safe to run on every start-up.
# --------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL,
    email         TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    subject     TEXT    NOT NULL,
    topic       TEXT    NOT NULL,
    difficulty  TEXT    NOT NULL DEFAULT 'Medium',
    content     TEXT    NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS quizzes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL,
    subject        TEXT    NOT NULL,
    topic          TEXT    NOT NULL,
    difficulty     TEXT    NOT NULL DEFAULT 'Medium',
    questions_json TEXT    NOT NULL,
    created_at     TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS quiz_results (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    quiz_id     INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    total       INTEGER NOT NULL,
    correct     INTEGER NOT NULL,
    wrong       INTEGER NOT NULL,
    percentage  REAL    NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (quiz_id) REFERENCES quizzes (id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS study_tasks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    subject     TEXT    NOT NULL,
    topic       TEXT    NOT NULL,
    task_date   TEXT    NOT NULL,
    duration    INTEGER NOT NULL DEFAULT 45,
    priority    TEXT    NOT NULL DEFAULT 'Medium',
    status      TEXT    NOT NULL DEFAULT 'pending',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_notes_user        ON notes (user_id);
CREATE INDEX IF NOT EXISTS idx_quizzes_user      ON quizzes (user_id);
CREATE INDEX IF NOT EXISTS idx_results_user      ON quiz_results (user_id);
CREATE INDEX IF NOT EXISTS idx_tasks_user_date   ON study_tasks (user_id, task_date);
"""


def get_db():
    """Return the request-wide SQLite connection (created on first use)."""
    if "db" not in g:
        connection = sqlite3.connect(DB_PATH)
        connection.row_factory = sqlite3.Row          # rows behave like dicts
        connection.execute("PRAGMA foreign_keys = ON")  # enforce relationships
        g.db = connection
    return g.db


def close_db(exception=None):
    """Close the connection at the end of the request."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create database.db and all tables if they do not exist yet."""
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA)
        connection.commit()
    return DB_PATH


if __name__ == "__main__":
    path = init_db()
    print(f"Database ready at: {path}")
