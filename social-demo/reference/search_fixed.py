"""Reference fix for features/search.py: a parameterized query.

Not given to the agents. Use it to check that the Security station's
fix behaves correctly, and as a fallback for the recorded demo.
"""
from flask import jsonify, redirect, render_template, request, session, url_for

from db import get_db



def register(app):
    @app.route("/search")
    def search():
        uid = session.get("user_id")
        if uid is None:
            return redirect(url_for("index"))
        q = request.args.get("q", "")

        # The user's input is passed as a parameter, never pasted into the SQL.
        rows = get_db().execute(
            "SELECT p.id, u.username, p.content, p.is_private FROM posts p "
            "JOIN users u ON u.id = p.user_id "
            "WHERE (p.is_private = 0 OR p.user_id = ?) "
            "AND p.content LIKE ? ORDER BY p.id DESC",
            (uid, f"%{q}%"),
        ).fetchall()

        if request.args.get("format") == "json":
            return jsonify([dict(r) for r in rows])
        return render_template("feed.html", posts=rows, query=q)
