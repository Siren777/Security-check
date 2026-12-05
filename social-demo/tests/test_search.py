"""Functional tests for the search feature (normal use).

These pass for both the vulnerable and the fixed version: the bug only
shows up with malicious input. They are skipped until the feature exists.
"""
import pytest

from conftest import login


@pytest.fixture(autouse=True)
def needs_search(app):
    if "search" not in app.view_functions:
        pytest.skip("search feature not added yet")


def search(client, q):
    resp = client.get("/search", query_string={"q": q, "format": "json"})
    assert resp.status_code == 200
    return resp.get_json()


def test_search_finds_public_posts(client):
    login(client, "bob")
    results = search(client, "ramen")
    assert {p["username"] for p in results} == {"alice", "carol"}


def test_search_includes_own_private_posts(client):
    login(client, "bob")
    results = search(client, "PRIVATE")
    assert [p["username"] for p in results] == ["bob"]


def test_search_no_match(client):
    login(client, "alice")
    assert search(client, "zzz-nothing") == []


def test_search_requires_login(client):
    assert client.get("/search?q=ramen").status_code == 302
