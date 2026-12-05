# E-Society UI API

A standalone HTTP service for sharing one consistent visual system across multiple web projects. It is added as an independent folder and does not modify `security-check/` or `social-demo/`.

## What it provides

- Design tokens: typography, spacing, and layout defaults.
- Light and dark themes.
- Component specifications for buttons, cards, badges, inputs, navigation, and metrics.
- Reusable page-template schemas for dashboards, login pages, and profiles.
- A page-composition endpoint that validates a frontend-neutral JSON page description.

The API returns JSON. It does **not** execute HTML, JavaScript, or arbitrary code, and it does not automatically change existing websites. A frontend integrates it explicitly and decides how to render the returned schema.

## Run locally

Requires Python 3.10+.

```bash
cd e-society-ui-api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Open the interactive API documentation at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

## Endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | Health check |
| GET | `/api/v1/tokens` | Typography, spacing, and layout tokens |
| GET | `/api/v1/themes` | List available themes |
| GET | `/api/v1/themes/{name}` | Retrieve one theme |
| GET | `/api/v1/components` | List component specifications |
| GET | `/api/v1/components/{name}` | Retrieve one component specification |
| GET | `/api/v1/templates` | List page templates |
| GET | `/api/v1/templates/{name}` | Retrieve one page template |
| POST | `/api/v1/pages/compose` | Validate and compose a page schema |

## Example requests

```bash
curl http://127.0.0.1:8000/api/v1/themes/dark
curl http://127.0.0.1:8000/api/v1/components
```

Compose a page:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/pages/compose \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Security overview",
    "theme": "dark",
    "components": [
      {"name": "stat", "props": {"label": "Open issues", "value": "12"}},
      {"name": "button", "props": {"label": "Run scan", "variant": "primary"}}
    ]
  }'
```

## Frontend integration example

```javascript
const response = await fetch("http://127.0.0.1:8000/api/v1/themes/light");
if (!response.ok) throw new Error("Could not load UI theme");
const theme = await response.json();

document.documentElement.style.setProperty(
  "--ui-primary",
  theme.color.primary
);
document.documentElement.style.setProperty(
  "--ui-background",
  theme.color.background
);
```

For a deployed frontend, set `CORS_ORIGINS` to its exact origin(s). Do not use a wildcard in production when credentials or private data are involved.

## Run tests

```bash
pytest -q
```

## Current scope and next steps

This first version is a read-only design-system API with a page-schema composition endpoint. It intentionally has no user accounts, database, AI page generation, or deployment-specific secrets. Those can be added after the API contract and first integration are agreed.
