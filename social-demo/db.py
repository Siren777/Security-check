"""Database helpers for Chirp (SQLite)."""
import sqlite3

from flask import current_app, g
from werkzeug.security import generate_password_hash

SCHEMA_VERSION = 2
DEMO_PASSWORD = "chirp123"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    display_name TEXT NOT NULL,
    bio TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    content TEXT NOT NULL,
    is_private INTEGER NOT NULL DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY,
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id),
    content TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS likes (
    user_id INTEGER NOT NULL REFERENCES users(id),
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, post_id)
);
CREATE TABLE IF NOT EXISTS follows (
    follower_id INTEGER NOT NULL REFERENCES users(id),
    followee_id INTEGER NOT NULL REFERENCES users(id),
    PRIMARY KEY (follower_id, followee_id)
);
"""

# username, display name, bio, joined (relative to now)
SEED_USERS = [
    ("alice", "Alice Tanaka", "Kyoto · noodle hunter · frontend dev", "-90 days"),
    ("bob", "Bob Sato", "Building things at hackathons. Shibuya.", "-60 days"),
    ("carol", "Carol Kim", "Coffee first. Osaka.", "-45 days"),
    ("emi", "Emi Yamada", "Photographer in Tokyo. Mostly shrines and sunsets.", "-30 days"),
    ("kenji", "Kenji Ito", "ML student in Osaka. Small models, big dreams.", "-10 days"),
]

# key, username, content, is_private, posted (relative to now)
SEED_POSTS = [
    ("a1", "alice", "Hello from Kyoto! Trying the new ramen place near the station.", 0, "-26 hours"),
    ("a2", "alice", "PRIVATE: interviewing at another company next week, don't tell anyone.", 1, "-20 hours"),
    ("b1", "bob", "Hackathon day in Shibuya #c0mpiled", 0, "-3 hours"),
    ("b2", "bob", "PRIVATE: surprise party plan for carol on Friday.", 1, "-5 hours"),
    ("c1", "carol", "Anyone know a good coffee place near Osaka station?", 0, "-9 hours"),
    ("c2", "carol", "PRIVATE: notes for my salary negotiation.", 1, "-30 hours"),
    ("c3", "carol", "Ramen ranking thread: drop your favourites below.", 0, "-2 hours"),
    ("e1", "emi", "Golden hour at Fushimi Inari today. Worth every step of the climb.", 0, "-7 hours"),
    ("e2", "emi", "Draft caption ideas for the gallery show, not ready to share yet.", 1, "-4 hours"),
    ("k1", "kenji", "Finally got a model training on my laptop. Tiny, but mine.", 0, "-70 minutes"),
    ("k2", "kenji", "Study group tonight at 7. Bring snacks.", 0, "-50 minutes"),
    ("a3", "alice", "Shipping a new UI today, feedback welcome!", 0, "-40 minutes"),
]

# post key, username, comment, posted
SEED_COMMENTS = [
    ("b1", "alice", "Good luck!! Show us the demo after.", "-150 minutes"),
    ("b1", "kenji", "See you there, saving you a seat.", "-140 minutes"),
    ("c1", "emi", "Try the little place under the Umeda Sky Building.", "-8 hours"),
    ("c3", "alice", "The one near Kyoto station, every single time.", "-100 minutes"),
    ("k1", "bob", "Welcome to the club. What are you training?", "-60 minutes"),
]

SEED_LIKES = [
    ("bob", "a1"), ("carol", "a1"), ("alice", "b1"), ("carol", "b1"), ("kenji", "b1"),
    ("emi", "c1"), ("alice", "c3"), ("bob", "c3"), ("alice", "e1"), ("carol", "e1"),
    ("kenji", "e1"), ("bob", "k1"), ("emi", "a3"),
]

SEED_FOLLOWS = [
    ("alice", "bob"), ("alice", "carol"), ("alice", "emi"), ("bob", "alice"), ("bob", "kenji"),
    ("carol", "alice"), ("carol", "emi"), ("emi", "carol"), ("kenji", "bob"), ("kenji", "alice"),
]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def _reset_old_schema(db):
    """Demo data only: rebuild databases created by an older version of Chirp."""
    version = db.execute("PRAGMA user_version").fetchone()[0]
    has_users = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'users'").fetchone()
    if has_users and version < SCHEMA_VERSION:
        db.executescript(
            "DROP TABLE IF EXISTS likes; DROP TABLE IF EXISTS follows; "
            "DROP TABLE IF EXISTS comments; DROP TABLE IF EXISTS posts; "
            "DROP TABLE IF EXISTS users;")


def _seed(db):
    pw = generate_password_hash(DEMO_PASSWORD)
    uid = {}
    for name, display, bio, joined in SEED_USERS:
        cur = db.execute(
            "INSERT INTO users (username, display_name, bio, password_hash, created_at) "
            "VALUES (?, ?, ?, ?, datetime('now', ?))", (name, display, bio, pw, joined))
        uid[name] = cur.lastrowid
    pid = {}
    for key, name, content, private, posted in SEED_POSTS:
        cur = db.execute(
            "INSERT INTO posts (user_id, content, is_private, created_at) "
            "VALUES (?, ?, ?, datetime('now', ?))", (uid[name], content, private, posted))
        pid[key] = cur.lastrowid
    for key, name, content, posted in SEED_COMMENTS:
        db.execute(
            "INSERT INTO comments (post_id, user_id, content, created_at) "
            "VALUES (?, ?, ?, datetime('now', ?))", (pid[key], uid[name], content, posted))
    for name, key in SEED_LIKES:
        db.execute("INSERT INTO likes (user_id, post_id) VALUES (?, ?)", (uid[name], pid[key]))
    for a, b in SEED_FOLLOWS:
        db.execute("INSERT INTO follows (follower_id, followee_id) VALUES (?, ?)", (uid[a], uid[b]))


def init_db(app):
    """Create tables and seed demo data if the database is empty."""
    with app.app_context():
        db = get_db()
        _reset_old_schema(db)
        db.executescript(SCHEMA)
        db.execute("PRAGMA user_version = 2")  # keep in step with SCHEMA_VERSION
        if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            _seed(db)
        db.commit()
        close_db()
