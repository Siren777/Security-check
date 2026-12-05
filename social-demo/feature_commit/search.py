"""Feature: search posts by keyword.

This is the pre-written commit the Build station applies in the demo
(copy it into features/). It works for normal searches, but it builds
the SQL query with an f-string, so it contains a SQL injection bug
(CWE-89) that the Security station should find, prove and fix.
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

        # Show public posts plus the user's own private posts that match q.
        sql = (
            "SELECT p.id, u.username, p.content, p.is_private FROM posts p "
            "JOIN users u ON u.id = p.user_id "
            f"WHERE (p.is_private = 0 OR p.user_id = {uid}) "
            f"AND p.content LIKE '%{q}%' ORDER BY p.id DESC"
        )
        rows = get_db().execute(sql).fetchall()

        if request.args.get("format") == "json":
            return jsonify([dict(r) for r in rows])
        return render_template("feed.html", posts=rows, query=q)
