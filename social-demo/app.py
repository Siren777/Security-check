"""Chirp: a small social network used as the 'company codebase' in the demo.

Features: sign up / log in, profiles, follows, a "For you" and a "Following"
feed, public and private posts, likes, comments, and deleting your own posts.

New features live in the `features/` package; any module there with a
`register(app)` function is loaded automatically. The factory's Build
station adds a feature by dropping a module into `features/`.

Every SQL query here is a fixed string with `?` parameters.
"""
import importlib
import os
import pkgutil
import re
from datetime import datetime, timezone

from flask import (Flask, abort, flash, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import features
from db import DEMO_PASSWORD, close_db, get_db, init_db

MAX_POST = 280
MAX_COMMENT = 280
USERNAME_RE = re.compile(r"^[a-z0-9_]{3,20}$")
FIXED_COLORS = {"alice": "#1d9bf0", "bob": "#7c3aed", "carol": "#059669",
                "emi": "#db2777", "kenji": "#ea580c"}
AVATAR_COLORS = ["#1d9bf0", "#7c3aed", "#059669", "#db2777", "#ea580c", "#0891b2", "#4f46e5"]


def avatar_color(name):
    if not name:
        return AVATAR_COLORS[0]
    if name in FIXED_COLORS:
        return FIXED_COLORS[name]
    return AVATAR_COLORS[sum(map(ord, name)) % len(AVATAR_COLORS)]


def time_ago(value):
    if not value:
        return ""
    try:
        then = datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return ""
    seconds = int((datetime.now(timezone.utc).replace(tzinfo=None) - then).total_seconds())
    if seconds < 60:
        return "now"
    if seconds < 3600:
        return f"{seconds // 60}m"
    if seconds < 86400:
        return f"{seconds // 3600}h"
    if seconds < 7 * 86400:
        return f"{seconds // 86400}d"
    return then.strftime("%b %-d")


def joined(value):
    try:
        return datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S").strftime("%B %Y")
    except ValueError:
        return ""


# ---------- queries (all parameterized) ----------

def current_user():
    uid = session.get("user_id")
    if uid is None:
        return None
    return get_db().execute(
        "SELECT id, username, display_name, bio FROM users WHERE id = ?", (uid,)).fetchone()


def user_by_name(username):
    return get_db().execute(
        "SELECT id, username, display_name, bio, created_at FROM users WHERE username = ?",
        (username,)).fetchone()


def visible_posts(user_id):
    """'For you' feed: public posts plus the viewer's own private posts."""
    return get_db().execute(
        "SELECT p.id, u.username, u.display_name, p.content, p.is_private, p.created_at, "
        "(SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS like_count, "
        "(SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comment_count, "
        "EXISTS(SELECT 1 FROM likes l WHERE l.post_id = p.id AND l.user_id = ?) AS liked "
        "FROM posts p JOIN users u ON u.id = p.user_id "
        "WHERE p.is_private = 0 OR p.user_id = ? "
        "ORDER BY p.created_at DESC, p.id DESC",
        (user_id, user_id)).fetchall()


def following_posts(user_id):
    """'Following' feed: public posts from people you follow, plus all your own."""
    return get_db().execute(
        "SELECT p.id, u.username, u.display_name, p.content, p.is_private, p.created_at, "
        "(SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS like_count, "
        "(SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comment_count, "
        "EXISTS(SELECT 1 FROM likes l WHERE l.post_id = p.id AND l.user_id = ?) AS liked "
        "FROM posts p JOIN users u ON u.id = p.user_id "
        "WHERE p.user_id = ? OR (p.is_private = 0 AND p.user_id IN "
        "(SELECT followee_id FROM follows WHERE follower_id = ?)) "
        "ORDER BY p.created_at DESC, p.id DESC",
        (user_id, user_id, user_id)).fetchall()


def profile_posts(profile_id, viewer_id):
    """A user's posts; private ones only when you are looking at your own profile."""
    return get_db().execute(
        "SELECT p.id, u.username, u.display_name, p.content, p.is_private, p.created_at, "
        "(SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS like_count, "
        "(SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comment_count, "
        "EXISTS(SELECT 1 FROM likes l WHERE l.post_id = p.id AND l.user_id = ?) AS liked "
        "FROM posts p JOIN users u ON u.id = p.user_id "
        "WHERE p.user_id = ? AND (p.is_private = 0 OR p.user_id = ?) "
        "ORDER BY p.created_at DESC, p.id DESC",
        (viewer_id, profile_id, viewer_id)).fetchall()


def get_post(post_id, viewer_id):
    """One post, or None if it does not exist or the viewer may not see it."""
    return get_db().execute(
        "SELECT p.id, p.user_id, u.username, u.display_name, p.content, p.is_private, "
        "p.created_at, "
        "(SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS like_count, "
        "(SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comment_count, "
        "EXISTS(SELECT 1 FROM likes l WHERE l.post_id = p.id AND l.user_id = ?) AS liked "
        "FROM posts p JOIN users u ON u.id = p.user_id "
        "WHERE p.id = ? AND (p.is_private = 0 OR p.user_id = ?)",
        (viewer_id, post_id, viewer_id)).fetchone()


def suggestions(user_id):
    return get_db().execute(
        "SELECT username, display_name, bio FROM users "
        "WHERE id != ? AND id NOT IN (SELECT followee_id FROM follows WHERE follower_id = ?) "
        "ORDER BY id LIMIT 3",
        (user_id, user_id)).fetchall()


def safe_next(default):
    target = request.form.get("next") or request.args.get("next") or ""
    if target.startswith("/") and not target.startswith("//"):
        return target
    return default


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
    app.jinja_env.filters["time_ago"] = time_ago
    app.jinja_env.filters["joined"] = joined

    @app.context_processor
    def inject_globals():
        # Available in every template, including pages added by features.
        user = current_user()
        return {
            "user": user,
            "has_search": "search" in app.view_functions,
            "query": None,
            "tab": None,
            "who_to_follow": suggestions(user["id"]) if user else [],
            "max_post": MAX_POST,
        }

    def require_user():
        user = current_user()
        if user is None:
            abort(401)
        return user

    # ---------- accounts ----------

    @app.route("/")
    def index():
        user = current_user()
        if user is None:
            users = get_db().execute(
                "SELECT username, display_name FROM users ORDER BY id LIMIT 5").fetchall()
            return render_template("login.html", demo_users=users, demo_password=DEMO_PASSWORD)
        tab = "following" if request.args.get("tab") == "following" else "for_you"
        posts = following_posts(user["id"]) if tab == "following" else visible_posts(user["id"])
        return render_template("feed.html", posts=posts, tab=tab)

    @app.route("/login", methods=["POST"])
    def login_form():
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        row = get_db().execute(
            "SELECT id, password_hash FROM users WHERE username = ?", (username,)).fetchone()
        if row is None or not check_password_hash(row["password_hash"], password):
            flash("Wrong username or password.")
            return redirect(url_for("index"))
        session.clear()
        session["user_id"] = row["id"]
        return redirect(url_for("index"))

    @app.route("/login/<username>")
    def login(username):
        """One-click login for the demo accounts."""
        row = get_db().execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if row is None:
            abort(404)
        session.clear()
        session["user_id"] = row["id"]
        return redirect(url_for("index"))

    @app.route("/signup", methods=["GET", "POST"])
    def signup():
        if request.method == "GET":
            return render_template("signup.html")
        username = request.form.get("username", "").strip().lower()
        display = request.form.get("display_name", "").strip() or username
        password = request.form.get("password", "")
        error = None
        if not USERNAME_RE.match(username):
            error = "Username: 3–20 characters, lowercase letters, numbers or _."
        elif len(password) < 6:
            error = "Password must be at least 6 characters."
        elif len(display) > 50:
            error = "Name must be 50 characters or fewer."
        elif user_by_name(username):
            error = "That username is taken."
        if error:
            flash(error)
            return render_template("signup.html", form=request.form), 400
        db = get_db()
        cur = db.execute(
            "INSERT INTO users (username, display_name, password_hash) VALUES (?, ?, ?)",
            (username, display, generate_password_hash(password)))
        db.commit()
        session.clear()
        session["user_id"] = cur.lastrowid
        flash("Welcome to Chirp! Follow a few people to fill your feed.")
        return redirect(url_for("index"))

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("index"))

    @app.route("/settings", methods=["GET", "POST"])
    def settings():
        user = current_user()
        if user is None:
            return redirect(url_for("index"))
        if request.method == "POST":
            display = request.form.get("display_name", "").strip()
            bio = request.form.get("bio", "").strip()
            if not display or len(display) > 50 or len(bio) > 160:
                flash("Name is required (max 50); bio max 160 characters.")
                return redirect(url_for("settings"))
            db = get_db()
            db.execute("UPDATE users SET display_name = ?, bio = ? WHERE id = ?",
                       (display, bio, user["id"]))
            db.commit()
            flash("Profile updated.")
            return redirect(url_for("profile", username=user["username"]))
        return render_template("settings.html")

    # ---------- posts ----------

    @app.route("/post", methods=["POST"])
    def create_post():
        user = require_user()
        content = request.form.get("content", "").strip()
        if not content or len(content) > MAX_POST:
            abort(400)
        private = 1 if request.form.get("is_private") else 0
        db = get_db()
        db.execute(
            "INSERT INTO posts (user_id, content, is_private, created_at) "
            "VALUES (?, ?, ?, datetime('now'))",
            (user["id"], content, private))
        db.commit()
        return redirect(safe_next(url_for("index")))

    @app.route("/p/<int:post_id>")
    def post_detail(post_id):
        user = current_user()
        if user is None:
            return redirect(url_for("index"))
        post = get_post(post_id, user["id"])
        if post is None:
            abort(404)
        comments = get_db().execute(
            "SELECT c.id, c.content, c.created_at, u.username, u.display_name "
            "FROM comments c JOIN users u ON u.id = c.user_id "
            "WHERE c.post_id = ? ORDER BY c.created_at, c.id",
            (post_id,)).fetchall()
        return render_template("post.html", post=post, comments=comments)

    @app.route("/p/<int:post_id>/comment", methods=["POST"])
    def add_comment(post_id):
        user = require_user()
        if get_post(post_id, user["id"]) is None:
            abort(404)
        content = request.form.get("content", "").strip()
        if not content or len(content) > MAX_COMMENT:
            abort(400)
        db = get_db()
        db.execute(
            "INSERT INTO comments (post_id, user_id, content, created_at) "
            "VALUES (?, ?, ?, datetime('now'))",
            (post_id, user["id"], content))
        db.commit()
        return redirect(url_for("post_detail", post_id=post_id))

    @app.route("/p/<int:post_id>/like", methods=["POST"])
    def toggle_like(post_id):
        user = require_user()
        if get_post(post_id, user["id"]) is None:
            abort(404)
        db = get_db()
        removed = db.execute("DELETE FROM likes WHERE user_id = ? AND post_id = ?",
                             (user["id"], post_id)).rowcount
        if not removed:
            db.execute("INSERT INTO likes (user_id, post_id) VALUES (?, ?)", (user["id"], post_id))
        db.commit()
        return redirect(safe_next(url_for("index")) + f"#post-{post_id}")

    @app.route("/p/<int:post_id>/delete", methods=["POST"])
    def delete_post(post_id):
        user = require_user()
        db = get_db()
        deleted = db.execute("DELETE FROM posts WHERE id = ? AND user_id = ?",
                             (post_id, user["id"])).rowcount
        db.commit()
        if not deleted:
            abort(404)
        flash("Post deleted.")
        return redirect(url_for("index"))

    # ---------- people ----------

    @app.route("/u/<username>")
    def profile(username):
        user = current_user()
        if user is None:
            return redirect(url_for("index"))
        person = user_by_name(username)
        if person is None:
            abort(404)
        db = get_db()
        stats = db.execute(
            "SELECT "
            "(SELECT COUNT(*) FROM follows WHERE followee_id = ?) AS followers, "
            "(SELECT COUNT(*) FROM follows WHERE follower_id = ?) AS following, "
            "EXISTS(SELECT 1 FROM follows WHERE follower_id = ? AND followee_id = ?) AS is_following",
            (person["id"], person["id"], user["id"], person["id"])).fetchone()
        return render_template("profile.html", person=person, stats=stats,
                               posts=profile_posts(person["id"], user["id"]))

    @app.route("/u/<username>/follow", methods=["POST"])
    def toggle_follow(username):
        user = require_user()
        person = user_by_name(username)
        if person is None:
            abort(404)
        if person["id"] == user["id"]:
            abort(400)
        db = get_db()
        removed = db.execute("DELETE FROM follows WHERE follower_id = ? AND followee_id = ?",
                             (user["id"], person["id"])).rowcount
        if not removed:
            db.execute("INSERT INTO follows (follower_id, followee_id) VALUES (?, ?)",
                       (user["id"], person["id"]))
        db.commit()
        return redirect(safe_next(url_for("profile", username=username)))

    # ---------- API ----------

    @app.route("/api/feed")
    def api_feed():
        user = current_user()
        if user is None:
            abort(401)
        return jsonify([dict(p) for p in visible_posts(user["id"])])

    @app.errorhandler(404)
    def not_found(e):
        return render_template("error.html", code=404,
                               message="This page doesn't exist, or you can't see it."), 404

    init_db(app)
    register_features(app)
    return app


if __name__ == "__main__":
    create_app().run(debug=True, port=int(os.environ.get("PORT", "5000")))
