"""E-Society UI API: a read-only HTTP design-system service."""

import os
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.catalog import COMPONENTS, THEMES, TOKENS, TEMPLATES

app = FastAPI(
    title="E-Society UI API",
    version="1.0.0",
    description=(
        "A standalone HTTP API that serves reusable design tokens, themes, "
        "component specifications, and page-template schemas."
    ),
    openapi_url="/openapi.json",
    docs_url="/docs",
)

origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://localhost:5173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class ComponentInstance(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    props: dict[str, Any] = Field(default_factory=dict)


class PageRequest(BaseModel):
    title: str = Field(default="New page", min_length=1, max_length=120)
    theme: str = "light"
    template: str | None = None
    components: list[ComponentInstance] = Field(default_factory=list, max_length=40)


@app.get("/", tags=["meta"])
def root():
    return {
        "name": "E-Society UI API",
        "version": app.version,
        "status": "ok",
        "docs": "/docs",
        "api_base": "/api/v1",
    }


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok", "service": "e-society-ui-api", "version": app.version}


@app.get("/api/v1/tokens", tags=["design system"])
def get_tokens():
    return TOKENS


@app.get("/api/v1/themes", tags=["design system"])
def list_themes():
    return {"themes": list(THEMES.keys())}


@app.get("/api/v1/themes/{theme_name}", tags=["design system"])
def get_theme(theme_name: str):
    theme = THEMES.get(theme_name)
    if theme is None:
        raise HTTPException(status_code=404, detail=f"Unknown theme: {theme_name}")
    return theme


@app.get("/api/v1/components", tags=["components"])
def list_components():
    return {
        "components": [
            {"name": name, **spec}
            for name, spec in COMPONENTS.items()
        ]
    }


@app.get("/api/v1/components/{component_name}", tags=["components"])
def get_component(component_name: str):
    component = COMPONENTS.get(component_name)
    if component is None:
        raise HTTPException(status_code=404, detail=f"Unknown component: {component_name}")
    return {"name": component_name, **component}


@app.get("/api/v1/templates", tags=["templates"])
def list_templates():
    return {
        "templates": [
            {"name": name, **spec}
            for name, spec in TEMPLATES.items()
        ]
    }


@app.get("/api/v1/templates/{template_name}", tags=["templates"])
def get_template(template_name: str):
    template = TEMPLATES.get(template_name)
    if template is None:
        raise HTTPException(status_code=404, detail=f"Unknown template: {template_name}")
    return {"name": template_name, **template}


@app.post("/api/v1/pages/compose", tags=["page composition"])
def compose_page(request: PageRequest):
    """Validate a page composition and return a renderer-neutral JSON schema."""
    theme = THEMES.get(request.theme)
    if theme is None:
        raise HTTPException(status_code=400, detail=f"Unknown theme: {request.theme}")

    template = None
    if request.template:
        template = TEMPLATES.get(request.template)
        if template is None:
            raise HTTPException(status_code=400, detail=f"Unknown template: {request.template}")

    resolved_components = []
    for item in request.components:
        spec = COMPONENTS.get(item.name)
        if spec is None:
            raise HTTPException(status_code=400, detail=f"Unknown component: {item.name}")
        allowed_props = set(spec.get("props", []))
        unsupported = sorted(set(item.props) - allowed_props)
        if unsupported:
            raise HTTPException(
                status_code=400,
                detail={
                    "component": item.name,
                    "unsupported_props": unsupported,
                },
            )
        resolved_components.append(
            {
                "name": item.name,
                "props": item.props,
                "spec": spec,
            }
        )

    return {
        "schema_version": "1.0",
        "title": request.title,
        "theme": theme,
        "template": (
            {"name": request.template, **template}
            if template is not None
            else None
        ),
        "components": resolved_components,
        "renderer_hint": "Render this JSON with your frontend framework; no HTML is executed by this API.",
    }
