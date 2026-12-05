# Feature request: search posts by keyword

**Requested by:** product team
**Codebase:** Chirp (`app.py`)

## What users want

A search box on the feed page. A logged-in user types a keyword and sees
matching posts.

## Rules

- Show public posts that contain the keyword.
- Also show the user's own private posts that contain the keyword.
- Never show other users' private posts.
- Newest first.
- Logged-out users are sent back to the home page.
- Support `?format=json` so tests and other services can use it.

## Where it goes

Add a module `features/search.py` with a `register(app)` function that adds a
`/search` route (GET, query parameter `q`). The feed page shows the search box
automatically once the route exists.

## Done when

- `pytest tests` passes.
- `pytest security` passes.
- `bandit -r features` reports no SQL injection findings.
