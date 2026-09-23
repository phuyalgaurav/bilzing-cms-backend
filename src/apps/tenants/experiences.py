"""Authoritative public experience catalogue.

Experience identity is intentionally separate from module presets.  Modules
control which CMS resources are available; an experience controls the public
composition that consumes those resources.
"""

from copy import deepcopy


EXPERIENCE_SCHEMA_VERSION = 1

EXPERIENCE_CATALOGUE = {
    "legacy": {"version": 1, "variants": ("default",), "settings": {}, "selectable": True},
    "school": {"version": 1, "variants": ("default",), "settings": {"locale": "en"}, "selectable": False},
    "law_firm": {"version": 1, "variants": ("default",), "settings": {"locale": "en"}, "selectable": False},
    "clinic": {"version": 1, "variants": ("default",), "settings": {"locale": "en"}, "selectable": False},
    "dentist": {"version": 1, "variants": ("default",), "settings": {"locale": "en"}, "selectable": False},
    "hotel": {"version": 1, "variants": ("default",), "settings": {"locale": "en"}, "selectable": False},
    "restaurant": {"version": 1, "variants": ("default",), "settings": {"locale": "en"}, "selectable": False},
    "retail": {"version": 1, "variants": ("default",), "settings": {"locale": "en"}, "selectable": False},
    "services": {"version": 1, "variants": ("default",), "settings": {"locale": "en"}, "selectable": False},
    "real_estate": {"version": 1, "variants": ("default",), "settings": {"locale": "en"}, "selectable": False},
    "portfolio": {"version": 1, "variants": ("default",), "settings": {"locale": "en"}, "selectable": False},
    "general_business": {"version": 1, "variants": ("default",), "settings": {"locale": "en"}, "selectable": False},
}


def default_experience():
    return {"id": "legacy", "version": 1, "variant": "default", "settings": {}}


def validate_experience(value, *, allow_unshipped=False):
    """Return a normalized immutable-ish dict or raise ValueError.

    The catalogue is the only place that can make an experience selectable.
    ``allow_unshipped`` is reserved for draft/admin tooling; public manifests
    should use the default strict behavior.
    """
    if value in (None, ""):
        return default_experience()
    if isinstance(value, str):
        value = {"id": value}
    if not isinstance(value, dict):
        raise ValueError("Experience must be an object.")
    experience_id = value.get("id") or "legacy"
    definition = EXPERIENCE_CATALOGUE.get(experience_id)
    if definition is None:
        raise ValueError(f"Unknown experience: {experience_id!r}.")
    if not definition["selectable"] and not allow_unshipped:
        raise ValueError(f"The {experience_id} experience is not released yet.")
    version = value.get("version", definition["version"])
    if version != definition["version"]:
        raise ValueError(f"Unsupported {experience_id} experience version: {version!r}.")
    variant = value.get("variant", "default")
    if variant not in definition["variants"]:
        raise ValueError(f"Unsupported {experience_id} experience variant: {variant!r}.")
    settings = value.get("settings", {})
    if not isinstance(settings, dict):
        raise ValueError("Experience settings must be an object.")
    normalized = {
        "id": experience_id,
        "version": version,
        "variant": variant,
        "settings": deepcopy(settings),
    }
    if experience_id == "legacy" and settings:
        raise ValueError("Legacy experience does not accept settings.")
    return normalized


def public_experience_catalogue():
    return [
        {
            "id": key,
            "version": value["version"],
            "variants": list(value["variants"]),
            "settings": deepcopy(value["settings"]),
            "selectable": value["selectable"],
        }
        for key, value in EXPERIENCE_CATALOGUE.items()
    ]


def validate_published_experience(value, *, previous=None):
    """Validate a publish target without preventing existing sites from rendering.

    An unreleased experience may remain live only when the tenant already has
    that same experience ID/version/variant published. It cannot be activated
    on a Legacy tenant or used to switch to another unreleased experience.
    Developers may still prepare and preview drafts through
    ``validate_experience(..., allow_unshipped=True)``.
    """
    try:
        return validate_experience(value)
    except ValueError as original_error:
        if previous is None:
            raise
        try:
            published = validate_experience(previous, allow_unshipped=True)
            proposed = validate_experience(value, allow_unshipped=True)
        except ValueError:
            raise original_error
        published_identity = (
            published["id"], published["version"], published["variant"]
        )
        proposed_identity = (
            proposed["id"], proposed["version"], proposed["variant"]
        )
        if published_identity != proposed_identity:
            raise original_error
        return proposed
