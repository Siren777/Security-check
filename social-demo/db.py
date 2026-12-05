"""Database helpers for the demo social app (SQLite)."""
import sqlite3

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    content TEXT NOT NULL,
    is_private INTEGER NOT NULL DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

SEED_USERS = ["alice", "bob", "carol"]

# (username, content, is_private)
SEED_POSTS = [
    ("alice", "Hello from Kyoto! Trying the new ramen place near the station.", 0),
    ("alice", "PRIVATE: interviewing at another company next week, don't tell anyone.", 1),
    ("bob", "Hackathon day in Shibuya #c0mpiled", 0),
    ("bob", "PRIVATE: surprise party plan for carol on Friday.", 1),
    ("carol", "Anyone know a good coffee place near Osaka station?", 0),
    ("carol", "PRIVATE: notes for my salary negotiation.", 1),
    ("carol", "Ramen ranking thread: drop your favourites below.", 0),
]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(app):
    """Create tables and seed demo data if the database is empty."""
    with app.app_context():
        db = get_db()
        db.executescript(SCHEMA)
        if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            for name in SEED_USERS:
                db.execute("INSERT INTO users (username) VALUES (?)", (name,))
            for name, content, private in SEED_POSTS:
                uid = db.execute("SELECT id FROM users WHERE username = ?", (name,)).fetchone()[0]
                db.execute(
                    "INSERT INTO posts (user_id, content, is_private) VALUES (?, ?, ?)",
                    (uid, content, private),
                )
            db.commit()
        close_db()
