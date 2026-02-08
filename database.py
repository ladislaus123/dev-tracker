import sqlite3
from datetime import datetime

DATABASE = "data/tracker.db"


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    import os
    os.makedirs(os.path.dirname(DATABASE), exist_ok=True)
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS developers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            developer_id INTEGER NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            details TEXT NOT NULL,
            validated INTEGER DEFAULT 0,
            validated_by TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (developer_id) REFERENCES developers(id) ON DELETE CASCADE
        );
    """)
    conn.close()


def add_developer(name):
    conn = get_db()
    conn.execute("INSERT INTO developers (name) VALUES (?)", (name,))
    conn.commit()
    conn.close()


def delete_developer(developer_id):
    conn = get_db()
    conn.execute("DELETE FROM developers WHERE id = ?", (developer_id,))
    conn.commit()
    conn.close()


def get_all_developers():
    conn = get_db()
    developers = conn.execute("SELECT * FROM developers ORDER BY name").fetchall()
    conn.close()
    return developers


def get_developer(developer_id):
    conn = get_db()
    developer = conn.execute("SELECT * FROM developers WHERE id = ?", (developer_id,)).fetchone()
    conn.close()
    return developer


def add_task(developer_id, start_time, end_time, details):
    conn = get_db()
    conn.execute(
        "INSERT INTO tasks (developer_id, start_time, end_time, details, created_at) VALUES (?, ?, ?, ?, ?)",
        (developer_id, start_time, end_time, details, datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()


def get_tasks_by_developer(developer_id):
    conn = get_db()
    tasks = conn.execute(
        "SELECT * FROM tasks WHERE developer_id = ? ORDER BY created_at DESC",
        (developer_id,),
    ).fetchall()
    conn.close()
    return tasks


def get_pending_tasks():
    conn = get_db()
    tasks = conn.execute(
        """SELECT tasks.*, developers.name AS developer_name
           FROM tasks JOIN developers ON tasks.developer_id = developers.id
           WHERE tasks.validated = 0
           ORDER BY tasks.created_at DESC""",
    ).fetchall()
    conn.close()
    return tasks


def get_report_data(start_date, end_date):
    conn = get_db()
    developers = conn.execute("SELECT * FROM developers ORDER BY name").fetchall()
    report = []
    for dev in developers:
        tasks = conn.execute(
            """SELECT * FROM tasks
               WHERE developer_id = ? AND start_time >= ? AND start_time < ?
               ORDER BY start_time""",
            (dev["id"], start_date, end_date),
        ).fetchall()
        report.append({"developer": dict(dev), "tasks": [dict(t) for t in tasks]})
    conn.close()
    return report


def validate_task(task_id, validated_by):
    conn = get_db()
    conn.execute(
        "UPDATE tasks SET validated = 1, validated_by = ? WHERE id = ?",
        (validated_by, task_id),
    )
    conn.commit()
    conn.close()
