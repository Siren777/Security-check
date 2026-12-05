"""Versioned design-system catalog returned by the HTTP API."""

THEMES = {
    "light": {
        "name": "light",
        "color": {
            "background": "#F8FAFC",
            "surface": "#FFFFFF",
            "surface_muted": "#F1F5F9",
            "text": "#0F172A",
            "text_muted": "#64748B",
            "border": "#E2E8F0",
            "primary": "#4F46E5",
            "primary_hover": "#4338CA",
            "accent": "#0EA5E9",
            "success": "#16A34A",
            "warning": "#D97706",
            "danger": "#DC2626",
        },
        "radius": {"sm": "6px", "md": "12px", "lg": "18px", "pill": "999px"},
        "shadow": {
            "card": "0 8px 24px rgba(15, 23, 42, 0.06)",
            "popover": "0 16px 40px rgba(15, 23, 42, 0.12)",
        },
    },
    "dark": {
        "name": "dark",
        "color": {
            "background": "#0B1120",
            "surface": "#111827",
            "surface_muted": "#1F2937",
            "text": "#F8FAFC",
            "text_muted": "#94A3B8",
            "border": "#334155",
            "primary": "#818CF8",
            "primary_hover": "#A5B4FC",
            "accent": "#38BDF8",
            "success": "#4ADE80",
            "warning": "#FBBF24",
            "danger": "#F87171",
        },
        "radius": {"sm": "6px", "md": "12px", "lg": "18px", "pill": "999px"},
        "shadow": {
            "card": "0 8px 24px rgba(0, 0, 0, 0.22)",
            "popover": "0 16px 40px rgba(0, 0, 0, 0.35)",
        },
    },
}

TOKENS = {
    "version": "1.0.0",
    "font": {
        "family": 'Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
        "size": {"xs": "12px", "sm": "14px", "md": "16px", "lg": "20px", "xl": "28px", "2xl": "36px"},
        "weight": {"regular": 400, "medium": 500, "semibold": 600, "bold": 700},
    },
    "spacing": {"1": "4px", "2": "8px", "3": "12px", "4": "16px", "6": "24px", "8": "32px", "12": "48px"},
    "layout": {"content_max_width": "1200px", "page_padding": "24px", "sidebar_width": "260px"},
}

COMPONENTS = {
    "button": {
        "description": "Action button with clear hierarchy and accessible focus states.",
        "variants": ["primary", "secondary", "outline", "ghost", "danger"],
        "sizes": ["sm", "md", "lg"],
        "defaults": {"variant": "primary", "size": "md", "radius": "md"},
        "props": ["label", "variant", "size", "disabled", "loading", "full_width"],
    },
    "card": {
        "description": "Surface container for related content.",
        "variants": ["default", "outlined", "elevated"],
        "defaults": {"variant": "default", "padding": 24, "radius": "lg"},
        "props": ["title", "description", "variant", "padding"],
    },
    "badge": {
        "description": "Compact status or category label.",
        "variants": ["neutral", "info", "success", "warning", "danger"],
        "defaults": {"variant": "neutral", "size": "sm"},
        "props": ["label", "variant", "size"],
    },
    "input": {
        "description": "Labeled text input with helper and error states.",
        "variants": ["default", "error"],
        "defaults": {"size": "md", "radius": "md"},
        "props": ["label", "placeholder", "hint", "error", "required", "disabled"],
    },
    "navbar": {
        "description": "Top navigation with brand, links, and account actions.",
        "defaults": {"height": 64, "sticky": True},
        "props": ["brand", "items", "show_account"],
    },
    "stat": {
        "description": "Metric card with a value, label, and optional trend.",
        "defaults": {"trend": "neutral"},
        "props": ["label", "value", "change", "trend"],
    },
}

TEMPLATES = {
    "dashboard": {
        "description": "Responsive application dashboard with navigation and metric cards.",
        "layout": {"type": "dashboard", "columns": 12, "sidebar": True, "header": True},
        "components": ["navbar", "stat", "card", "badge"],
    },
    "login": {
        "description": "Centered authentication form with a calm, minimal visual hierarchy.",
        "layout": {"type": "centered", "max_width": "440px"},
        "components": ["card", "input", "button"],
    },
    "profile": {
        "description": "Profile overview with identity, account details, and activity panels.",
        "layout": {"type": "content", "columns": 12},
        "components": ["card", "badge", "stat", "button"],
    },
}
