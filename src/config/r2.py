"""Cloudflare R2 configuration helpers shared by Django settings and repairs."""

from urllib.parse import urlsplit, urlunsplit


def normalize_r2_endpoint(endpoint: str, bucket_name: str) -> str:
    """Return the account-level S3 endpoint expected by boto/django-storages.

    Cloudflare displays bucket-scoped URLs in a few places, but boto receives the
    bucket separately. Keeping ``/<bucket>`` on the endpoint makes it write keys
    below an extra bucket-name prefix, while public/custom-domain URLs omit that
    prefix and consequently return 404.
    """

    value = (endpoint or "").strip().rstrip("/")
    bucket = (bucket_name or "").strip().strip("/")
    if not value or not bucket:
        return value
    parsed = urlsplit(value)
    path_parts = [part for part in parsed.path.split("/") if part]
    if path_parts and path_parts[-1] == bucket:
        path_parts.pop()
    path = f"/{'/'.join(path_parts)}" if path_parts else ""
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))
