"""Hostname normalization for the shared-runtime domain registry."""

from urllib.parse import urlsplit


def normalize_hostname(value):
    """Return a hostname without scheme, port, whitespace, or trailing dot."""
    raw = str(value or "").strip().lower().rstrip(".")
    if not raw:
        return ""
    parsed = urlsplit(raw if "://" in raw else f"//{raw}")
    return (parsed.hostname or "").lower().rstrip(".")


def runtime_url(hostname, local_port):
    """Build the browser URL while keeping TenantDomain hostnames port-free."""
    scheme = "http" if hostname.endswith(".localhost") else "https"
    port = f":{local_port}" if hostname.endswith(".localhost") else ""
    return f"{scheme}://{hostname}{port}"
