"""Default and normalization helpers for the runtime admin theme."""

from copy import deepcopy
import re

from django.core.exceptions import ValidationError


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


# The public site is intentionally a separate design system from the tenant
# administration.  These are the safe, documented tokens that the shared
# consumer renderer understands.  A tenant may start from its admin palette,
# but publishing a website theme never changes the admin experience.
DEFAULT_SITE_THEME = {
    "primary_color": "#1d4ed8",
    "secondary_color": "#18212f",
    "accent_color": "#d8ff3e",
    "background_color": "#f3f1eb",
    "surface_color": "#ffffff",
    "text_color": "#172033",
    "muted_text_color": "#5f6978",
    "border_color": "#d0d5dd",
    "font_family": "Arial, sans-serif",
    "heading_font_family": "Arial, sans-serif",
    "content_width": "100%",
    "content_gutter": "28px",
    "header_height": "82px",
    "border_radius": "18px",
    "card_radius": "18px",
    "media_radius": "18px",
    "control_radius": "999px",
    "panel_radius": "13px",
    "border_width": "1px",
    "section_spacing": "104px",
    "page_spacing": "72px",
    "card_padding": "25px",
    "body_size": "16px",
    "body_line_height": "1.6",
    "heading_tracking": "-0.06em",
    "motion_duration": "220ms",
    "motion_distance": "8px",
    "card_style": "bordered",
    "navigation_style": "glass",
    "shadow_style": "soft",
    "presentation_style": "institutional",
}

SITE_THEME_COLOR_KEYS = {
    "primary_color", "secondary_color", "accent_color", "background_color",
    "surface_color", "text_color", "muted_text_color", "border_color",
}
SITE_THEME_LENGTH_KEYS = {
    "content_width", "content_gutter", "header_height", "border_radius",
    "card_radius", "media_radius", "control_radius", "panel_radius",
    "border_width", "section_spacing", "page_spacing", "card_padding",
    "body_size", "motion_distance",
}
SITE_THEME_TEXT_KEYS = {"font_family", "heading_font_family"}
SITE_THEME_CHOICE_KEYS = {
    "card_style": {"flat", "bordered", "elevated"},
    "navigation_style": {"solid", "glass"},
    "shadow_style": {"none", "soft", "strong"},
    "presentation_style": {
        "institutional", "catalog", "services", "hospitality", "community"
    },
}
_COLOR_PATTERN = re.compile(r"^(#[0-9a-f]{3,8}|rgba?\([\d\s,.%]+\))$", re.IGNORECASE)
_SIMPLE_LENGTH = r"\d+(?:\.\d+)?(?:px|rem|em|vw|vh|%|ch)"
_LENGTH_PATTERN = re.compile(
    rf"^(?:0|{_SIMPLE_LENGTH}|clamp\({_SIMPLE_LENGTH},\s*{_SIMPLE_LENGTH},\s*{_SIMPLE_LENGTH}\))$"
)
_FONT_PATTERN = re.compile(r"^[\w\s,'\-]+(?:,\s*[\w\s,'\-]+)*$")
_LINE_HEIGHT_PATTERN = re.compile(r"^\d+(?:\.\d+)?$")
_TRACKING_PATTERN = re.compile(r"^-?(?:0|\d+(?:\.\d+)?(?:px|rem|em))$")
_DURATION_PATTERN = re.compile(r"^(?:0|\d+(?:\.\d+)?(?:ms|s))$")


def _opaque_rgb(value):
    value = str(value).strip().lower()
    if value.startswith("#"):
        raw = value[1:]
        if len(raw) in {3, 4}:
            raw = "".join(character * 2 for character in raw)
        if len(raw) not in {6, 8} or (len(raw) == 8 and raw[6:] != "ff"):
            return None
        return tuple(int(raw[index:index + 2], 16) for index in (0, 2, 4))
    match = re.fullmatch(r"rgba?\(([^)]+)\)", value)
    if not match:
        return None
    parts = [part.strip() for part in match.group(1).split(",")]
    if len(parts) not in {3, 4} or (len(parts) == 4 and parts[3] not in {"1", "1.0", "100%"}):
        return None
    channels = []
    for part in parts[:3]:
        try:
            channel = round(float(part[:-1]) * 2.55) if part.endswith("%") else round(float(part))
        except ValueError:
            return None
        if not 0 <= channel <= 255:
            return None
        channels.append(channel)
    return tuple(channels)


def _relative_luminance(rgb):
    channels = []
    for value in rgb:
        channel = value / 255
        channels.append(channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def _contrast_ratio(first, second):
    light, dark = sorted((_relative_luminance(first), _relative_luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def default_site_theme():
    """Return an independent public-site token set."""
    return deepcopy(DEFAULT_SITE_THEME)


def normalized_site_theme(theme, fallback=None):
    """Merge site tokens safely, retaining forward-compatible extensions."""
    site_fallback = {
        key: value for key, value in (fallback or {}).items()
        if key in DEFAULT_SITE_THEME
        and (key not in SITE_THEME_LENGTH_KEYS or _LENGTH_PATTERN.fullmatch(str(value)))
    }
    return {**default_site_theme(), **site_fallback, **(theme or {})}


def validate_site_theme(theme, fallback=None):
    """Validate values that become CSS custom properties in the public site."""
    if not isinstance(theme, dict):
        raise ValidationError("site_theme must be a JSON object.")
    normalized = normalized_site_theme(theme, fallback)
    errors = []
    for key in SITE_THEME_COLOR_KEYS:
        if not _COLOR_PATTERN.fullmatch(str(normalized[key])):
            errors.append(f"{key} must be a hex, rgb(), or rgba() color.")
    for key in SITE_THEME_LENGTH_KEYS:
        if not _LENGTH_PATTERN.fullmatch(str(normalized[key])):
            errors.append(f"{key} must be 0, a CSS length such as 18px, or a three-length clamp().")
    for key in SITE_THEME_TEXT_KEYS:
        if not _FONT_PATTERN.fullmatch(str(normalized[key])):
            errors.append(f"{key} contains unsupported characters.")
    if not _LINE_HEIGHT_PATTERN.fullmatch(str(normalized["body_line_height"])):
        errors.append("body_line_height must be a unitless number such as 1.6.")
    if not _TRACKING_PATTERN.fullmatch(str(normalized["heading_tracking"])):
        errors.append("heading_tracking must be a CSS length such as -0.06em.")
    if not _DURATION_PATTERN.fullmatch(str(normalized["motion_duration"])):
        errors.append("motion_duration must be 0 or a duration such as 220ms.")
    for key, choices in SITE_THEME_CHOICE_KEYS.items():
        if normalized[key] not in choices:
            errors.append(f"{key} must be one of: {', '.join(sorted(choices))}.")
    semantic_colors = {
        key: _opaque_rgb(normalized[key])
        for key in {"primary_color", "accent_color", "background_color", "surface_color", "text_color", "muted_text_color", "secondary_color"}
    }
    for foreground, background, label in (
        ("text_color", "background_color", "body text on the page background"),
        ("text_color", "surface_color", "body text on cards and forms"),
        ("muted_text_color", "background_color", "muted text on the page background"),
        ("muted_text_color", "surface_color", "muted text on cards and forms"),
        ("surface_color", "secondary_color", "CTA and footer text"),
    ):
        foreground_rgb = semantic_colors[foreground]
        background_rgb = semantic_colors[background]
        if foreground_rgb is None or background_rgb is None:
            errors.append(f"{foreground} and {background} must be opaque colors so {label} can be checked.")
        elif _contrast_ratio(foreground_rgb, background_rgb) < 4.5:
            errors.append(f"{foreground} and {background} need at least 4.5:1 contrast for {label}.")
    if normalized["presentation_style"] == "catalog":
        primary_rgb = semantic_colors["primary_color"]
        accent_rgb = semantic_colors["accent_color"]
        if primary_rgb is None or accent_rgb is None:
            errors.append("primary_color and accent_color must be opaque colors so catalog actions can be checked.")
        elif _contrast_ratio(primary_rgb, accent_rgb) < 4.5:
            errors.append("primary_color and accent_color need at least 4.5:1 contrast for catalog actions.")
    if errors:
        raise ValidationError(errors)
    return normalized


ADMIN_THEME_HELP_TEXT = (
    "Runtime admin branding. Change brand_name and upload branding assets; "
    "primary_color, secondary_color, accent_color, background_color, "
    "surface_color, text_color and muted_text_color; font_family and "
    "heading_font_family; border_radius (for example 0.75rem); "
    "sidebar_position (left/right); sidebar_style (solid/soft); content_width; "
    "density; workspace name, breadcrumb, search and sidebar defaults; and "
    "support_url. Leave optional settings empty to use built-in fallbacks. "
    "Unknown keys are preserved."
)
