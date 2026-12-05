# Chirp: demo codebase for the Self-Improving Private Security Agent

A small Flask + SQLite social network that stands in for a company's private
codebase: sign up and log in, profiles, follows, a "For you" and a "Following"
feed, public and private posts, likes, replies, and deleting your own posts.
Demo accounts: alice, bob, carol, emi, kenji (password `chirp123`, or one-click
login on the start page). The factory builds a new feature into it, and the Security station
has to catch the vulnerability that feature introduces.

## Layout

| Path | What it is |
| --- | --- |
| `app.py`, `db.py` | The base app (all queries parameterized) |
| `templates/`, `static/` | Pages and styling |
| `features/` | Where new features go; modules here load automatically |
| `FEATURE_REQUEST.md` | The spec the Spec station reads |
| `feature_commit/search.py` | The pre-written feature the Build station applies. **Contains a SQL injection bug on purpose** |
| `tests/` | Unit and functional tests (Test station) |
| `security/test_exploit_sqli_search.py` | Exploit test (Security station's proof) |
| `reference/search_fixed.py` | Correct fix, for checking and as a demo fallback. Keep it away from the agents |

## Run it

```bash
pip install -r requirements.txt
python app.py            # http://127.0.0.1:5000, log in as alice, bob or carol
```

Delete `chirp.db` to reset the data.

## Demo flow, station by station

```bash
# 1. Build: apply the feature
cp feature_commit/search.py features/search.py

# 2. Test: normal behaviour works
pytest tests                  # all pass

# 3. Security: the scanner flags it, the exploit proves it
bandit -r features            # B608: SQL built from strings
pytest security               # FAILS: other users' private posts leak

# 4. Fix: the agent rewrites the query with parameters
#    (to check by hand: cp reference/search_fixed.py features/search.py)
pytest tests security         # all pass
bandit -r features            # no SQL injection finding

# Reset to the base app
rm features/search.py
```

## The bug in one line

`features/search.py` pastes the search text straight into the SQL:

```python
f"AND p.content LIKE '%{q}%'"
```

Searching for `' OR 1=1 --` closes the quote, adds a condition that is always
true, and comments out the rest, so the search returns every post, including
other users' private ones. The fix passes `q` as a parameter (`LIKE ?`).
