import tempfile
import unittest
from pathlib import Path

from demo.app import create_app, initialize


class SearchTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        database = Path(directory.name) / "test.sqlite3"
        initialize(database)
        self.client = create_app(database, "unit-test-key").test_client()

    def search(self, keyword, **extra):
        return self.client.get("/posts/search", query_string={"q": keyword, **extra})

    def test_anonymous_only_sees_public_posts(self):
        self.assertEqual([row["id"] for row in self.search("coffee").json], [1, 4, 5, 6])

    def test_signed_in_viewer_also_sees_own_private_post(self):
        with self.client.session_transaction() as session:
            session["viewer"] = "alice"
        self.assertEqual([row["id"] for row in self.search("coffee").json], [1, 2, 4, 5, 6])

    def test_query_string_cannot_select_viewer(self):
        self.assertEqual(self.search("diary", viewer="alice").json, [])

    def test_searches_for_literal_percent(self):
        self.assertEqual([row["id"] for row in self.search("100%").json], [4])

    def test_searches_for_apostrophe(self):
        self.assertEqual([row["id"] for row in self.search("O'Brien").json], [6])

    def test_rejects_missing_empty_and_long_terms(self):
        for term in ("", " ", "a" * 201):
            self.assertEqual(self.search(term).status_code, 400)
        self.assertEqual(self.client.get("/posts/search").status_code, 400)

    def test_browser_page_shows_only_visible_results(self):
        response = self.client.get("/demo/search", query_string={"q": "coffee"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("Search results (4)", response.get_data(as_text=True))
        self.assertIn("coffee in Tokyo", response.get_data(as_text=True))
        self.assertNotIn("coffee diary", response.get_data(as_text=True))
        self.assertNotIn("coffee notes", response.get_data(as_text=True))

    def test_browser_page_handles_empty_results_and_overlong_terms(self):
        response = self.client.get("/demo/search", query_string={"q": "unmatched"})
        self.assertIn("No matching posts.", response.get_data(as_text=True))
        response = self.client.get("/demo/search", query_string={"q": "a" * 201})
        self.assertEqual(response.status_code, 400)
