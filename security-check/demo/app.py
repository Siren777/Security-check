import sqlite3
from contextlib import closing
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, session


def initialize(database):
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY, owner TEXT NOT NULL, public INTEGER NOT NULL,
            body TEXT NOT NULL
        )""")
        connection.executemany("INSERT OR IGNORE INTO posts VALUES (?, ?, ?, ?)", [
            (1, "alice", 1, "coffee in Tokyo"),
            (2, "alice", 0, "coffee diary"),
            (3, "bob", 0, "coffee notes"),
            (4, "bob", 1, "100% coffee"),
            (5, "bob", 1, "1000 coffees"),
            (6, "alice", 1, "O'Brien's coffee"),
        ])


def create_app(database, secret_key):
    app = Flask(__name__)
    app.secret_key = secret_key
    app.config.update(MAX_CONTENT_LENGTH=1_050_000, TRUSTED_HOSTS=["localhost", "127.0.0.1"])
    from demo.review import review
    app.register_blueprint(review)

    def visible_posts(keyword):
        # Escape LIKE wildcards separately from SQL parameter binding.
        escaped = keyword.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        viewer = session.get("viewer")
        with closing(sqlite3.connect(database)) as connection:
            posts = connection.execute(
                "SELECT id, owner, body FROM posts "
                "WHERE (public = 1 OR owner = ?) AND body LIKE ? ESCAPE '!' ORDER BY id",
                (viewer, "%" + escaped + "%"),
            ).fetchall()
        return [dict(id=post_id, owner=owner, body=body)
                for post_id, owner, body in posts]

    @app.get("/demo/search")
    def index():
        keyword = request.args.get("q", "").strip()
        if len(keyword) > 200:
            return render_template("search.html", keyword="", posts=None,
                                   error="Enter a search term of 200 characters or fewer."), 400
        posts = visible_posts(keyword) if keyword else None
        return render_template("search.html", keyword=keyword, posts=posts)

    @app.get("/posts/search")
    def search():
        keyword = request.args.get("q", "").strip()
        if not keyword or len(keyword) > 200:
            abort(400)
        return jsonify(visible_posts(keyword))

    return app


if __name__ == "__main__":
    import os
    import secrets

    Path(".factory").mkdir(exist_ok=True, mode=0o700)
    database = Path(".factory/demo.sqlite3")
    initialize(database)
    create_app(database, secrets.token_hex(32)).run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")))
