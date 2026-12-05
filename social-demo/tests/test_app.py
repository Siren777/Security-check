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


# ---------- social features ----------

def post_id_of(client, text):
    return next(p["id"] for p in client.get("/api/feed").get_json() if text in p["content"])


def test_signup_and_password_login(client):
    resp = client.post("/signup", data={"username": "newbie", "display_name": "New Bie",
                                        "password": "secret1"})
    assert resp.status_code == 302
    client.get("/logout")
    assert client.post("/login", data={"username": "newbie", "password": "wrong!"}).status_code == 302
    assert client.get("/api/feed").status_code == 401
    client.post("/login", data={"username": "newbie", "password": "secret1"})
    assert client.get("/api/feed").status_code == 200


def test_signup_rejects_bad_or_taken_username(client):
    assert client.post("/signup", data={"username": "A!", "password": "secret1"}).status_code == 400
    assert client.post("/signup", data={"username": "alice", "password": "secret1"}).status_code == 400


def test_like_toggles(client):
    login(client, "bob")
    pid = post_id_of(client, "Shipping a new UI")
    before = next(p for p in client.get("/api/feed").get_json() if p["id"] == pid)["like_count"]
    client.post(f"/p/{pid}/like")
    after = next(p for p in client.get("/api/feed").get_json() if p["id"] == pid)
    assert after["like_count"] == before + 1 and after["liked"]
    client.post(f"/p/{pid}/like")
    again = next(p for p in client.get("/api/feed").get_json() if p["id"] == pid)
    assert again["like_count"] == before and not again["liked"]


def test_comment_appears_on_post_page(client):
    login(client, "carol")
    pid = post_id_of(client, "Hackathon day")
    client.post(f"/p/{pid}/comment", data={"content": "Go team!"})
    assert "Go team!" in client.get(f"/p/{pid}").get_data(as_text=True)


def test_cannot_open_or_like_someone_elses_private_post(client):
    login(client, "alice")
    pid = post_id_of(client, "interviewing at another company")
    client.get("/logout")
    login(client, "bob")
    assert client.get(f"/p/{pid}").status_code == 404
    assert client.post(f"/p/{pid}/like").status_code == 404


def test_profile_hides_private_posts_from_others(client):
    login(client, "bob")
    page = client.get("/u/alice").get_data(as_text=True)
    assert "Alice Tanaka" in page and "interviewing" not in page
    client.get("/logout")
    login(client, "alice")
    assert "interviewing" in client.get("/u/alice").get_data(as_text=True)


def test_follow_changes_following_feed(client):
    login(client, "carol")
    assert "Study group" not in client.get("/?tab=following").get_data(as_text=True)
    client.post("/u/kenji/follow")
    assert "Study group" in client.get("/?tab=following").get_data(as_text=True)
    client.post("/u/kenji/follow")
    assert "Study group" not in client.get("/?tab=following").get_data(as_text=True)


def test_only_owner_can_delete(client):
    login(client, "bob")
    pid = post_id_of(client, "Hackathon day")
    client.get("/logout")
    login(client, "alice")
    assert client.post(f"/p/{pid}/delete").status_code == 404
    client.get("/logout")
    login(client, "bob")
    client.post(f"/p/{pid}/delete")
    assert all(p["id"] != pid for p in client.get("/api/feed").get_json())


def test_post_length_limit(client):
    login(client, "alice")
    assert client.post("/post", data={"content": "x" * 281}).status_code == 400


def test_pages_render(client):
    assert "Happening now" in client.get("/").get_data(as_text=True)
    login(client, "emi")
    for url in ["/", "/?tab=following", "/u/emi", "/u/bob", "/settings"]:
        assert client.get(url).status_code == 200, url
    assert client.get("/u/nobody").status_code == 404
