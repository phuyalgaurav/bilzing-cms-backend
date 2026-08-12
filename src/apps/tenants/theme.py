"""Default and normalization helpers for the runtime admin theme."""

from copy import deepcopy


DEFAULT_ADMIN_THEME = {
    "brand_name": "Content Studio",
    "logo_url": "",
    "favicon_url": "",
    "primary_color": "#2563eb",
    "secondary_color": "#0f172a",
    "accent_color": "#f59e0b",
    "background_color": "#f5f6f8",
    "surface_color": "#ffffff",
    "text_color": "#171717",
    "muted_text_color": "#737373",
    "border_color": "#e4e4e7",
    "brand_contrast_color": "#ffffff",
    "danger_color": "#b91c1c",
    "font_family": "Geist",
    "heading_font_family": "Geist",
    "border_radius": "0.75rem",
    "sidebar_position": "left",
    "sidebar_style": "solid",
    "content_width": "wide",
    "density": "comfortable",
    "show_workspace_name": True,
    "show_breadcrumbs": True,
    "show_sidebar_search": True,
    "default_sidebar_collapsed": False,
    "login_message": "",
    "login_background_url": "",
    "support_url": "",
}


def default_admin_theme():
    """Return an independent object suitable for a JSONField default."""
    return deepcopy(DEFAULT_ADMIN_THEME)


def normalized_admin_theme(theme):
    """Restore documented keys while retaining tenant values and extensions."""
    return {**default_admin_theme(), **(theme or {})}


ADMIN_THEME_HELP_TEXT = (
    "Runtime admin branding. Change brand_name; logo_url and favicon_url; "
    "primary_color, secondary_color, accent_color, background_color, "
    "surface_color, text_color and muted_text_color; font_family and "
    "heading_font_family; border_radius (for example 0.75rem); "
    "sidebar_position (left/right); sidebar_style (solid/soft); content_width; "
    "density; workspace name, breadcrumb, search and sidebar defaults; "
    "login_background_url; and support_url. Leave an optional URL empty to "
    "hide or use the built-in fallback. Unknown keys are preserved."
)
