"""Chirp: a tiny social media app used as the 'company codebase' in the demo.

Base version: login, a feed, and posting (public or private).
New features live in the `features/` package; any module there with a
`register(app)` function is loaded automatically. The factory's Build
station adds a feature by dropping a module into `features/`.
"""
import importlib
import os
import pkgutil

from flask import (Flask, abort, jsonify, redirect, render_template,
                   request, session, url_for)

import features
from db import close_db, get_db, init_db

DEMO_USERS = ["alice", "bob", "carol"]
AVATAR_COLORS = ["#1d9bf0", "#7c3aed", "#059669", "#db2777", "#ea580c", "#0891b2"]


FIXED_COLORS = {"alice": "#1d9bf0", "bob": "#7c3aed", "carol": "#059669"}


def avatar_color(name):
    if name in FIXED_COLORS:
        return FIXED_COLORS[name]
    return AVATAR_COLORS[sum(map(ord, name)) % len(AVATAR_COLORS)]


def current_user():
    uid = session.get("user_id")
    if uid is None:
        return None
    return get_db().execute("SELECT id, username FROM users WHERE id = ?", (uid,)).fetchone()


def visible_posts(user_id):
    """Public posts plus the viewer's own private posts."""
    return get_db().execute(
        "SELECT p.id, u.username, p.content, p.is_private FROM posts p "
        "JOIN users u ON u.id = p.user_id "
        "WHERE p.is_private = 0 OR p.user_id = ? ORDER BY p.id DESC",
        (user_id,),
    ).fetchall()


def register_features(app):
    for mod in pkgutil.iter_modules(features.__path__):
        module = importlib.import_module(f"features.{mod.name}")
        if hasattr(module, "register"):
            module.register(app)


def create_app(db_path=None):
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-me")
    app.config["DATABASE"] = db_path or os.environ.get("DATABASE", "chirp.db")
    app.teardown_appcontext(close_db)
    app.jinja_env.filters["avatar_color"] = avatar_color

    @app.context_processor
    def inject_globals():
        # Available in every template, including pages added by features.
        return {"user": current_user(), "has_search": "search" in app.view_functions,
                "query": None, "demo_users": DEMO_USERS}

    @app.route("/")
    def index():
        user = current_user()
        if user is None:
            return render_template("login.html")
        return render_template("feed.html", posts=visible_posts(user["id"]))

    @app.route("/login/<username>")
    def login(username):
        row = get_db().execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if row is None:
            abort(404)
        session["user_id"] = row["id"]
        return redirect(url_for("index"))

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("index"))

    @app.route("/post", methods=["POST"])
    def create_post():
        user = current_user()
        if user is None:
            abort(401)
        content = request.form.get("content", "").strip()
        if not content:
            abort(400)
        private = 1 if request.form.get("is_private") else 0
        db = get_db()
        db.execute(
            "INSERT INTO posts (user_id, content, is_private) VALUES (?, ?, ?)",
            (user["id"], content, private),
        )
        db.commit()
        return redirect(url_for("index"))

    @app.route("/api/feed")
    def api_feed():
        user = current_user()
        if user is None:
            abort(401)
        return jsonify([dict(p) for p in visible_posts(user["id"])])

    init_db(app)
    register_features(app)
    return app


if __name__ == "__main__":
    create_app().run(debug=True, port=5000)
