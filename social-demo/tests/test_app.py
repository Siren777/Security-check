"""Tests for the base app (no features)."""
from conftest import login


def test_feed_requires_login(client):
    assert client.get("/api/feed").status_code == 401


def test_feed_hides_other_users_private_posts(client):
    login(client, "bob")
    posts = client.get("/api/feed").get_json()
    leaked = [p for p in posts if p["is_private"] and p["username"] != "bob"]
    assert leaked == []


def test_feed_shows_own_private_posts(client):
    login(client, "alice")
    posts = client.get("/api/feed").get_json()
    assert any(p["is_private"] and p["username"] == "alice" for p in posts)


def test_create_post(client):
    login(client, "carol")
    client.post("/post", data={"content": "Testing 123"})
    posts = client.get("/api/feed").get_json()
    assert posts[0]["content"] == "Testing 123"
