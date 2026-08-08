"""Cloudflare DNS automation for tenant admin custom domains."""

from urllib.parse import quote

import requests
from django.conf import settings

API_ROOT = "https://api.cloudflare.com/client/v4"
VERCEL_CNAME = "cname.vercel-dns.com"
VERCEL_APEX_ADDRESS = "76.76.21.21"


class CloudflareConfigurationError(RuntimeError):
    pass


def _enabled():
    return bool(
        settings.CLOUDFLARE_API_TOKEN
        and settings.CLOUDFLARE_ZONE_ID
        and settings.CLOUDFLARE_ZONE_NAME
    )


def _headers():
    return {"Authorization": f"Bearer {settings.CLOUDFLARE_API_TOKEN}"}


def _zone_name(domain):
    zone = settings.CLOUDFLARE_ZONE_NAME.lower().strip(".")
    if domain == zone or domain.endswith(f".{zone}"):
        return zone
    raise CloudflareConfigurationError(
        f"{domain} is outside the configured Cloudflare zone {zone}"
    )


def _request(method, path, **kwargs):
    response = requests.request(
        method, f"{API_ROOT}{path}", headers=_headers(), timeout=30, **kwargs
    )
    payload = response.json()
    if not response.ok or not payload.get("success", False):
        errors = payload.get("errors") or []
        detail = "; ".join(str(item.get("message", item)) for item in errors)
        raise CloudflareConfigurationError(detail or "Cloudflare DNS request failed")
    return payload.get("result")


def configure_tenant_domain(domain):
    """Create or update the DNS-only Vercel record for one tenant hostname.

    Returns a status dict. Never raises — DNS setup is best-effort so that
    deployment can still succeed when Cloudflare is misconfigured.
    """
    if not _enabled():
        return {"status": "skipped", "message": "Cloudflare DNS is not configured"}
    try:
        domain = domain.lower().strip().rstrip(".")
        zone = _zone_name(domain)
        record_type = "A" if domain == zone else "CNAME"
        content = VERCEL_APEX_ADDRESS if record_type == "A" else VERCEL_CNAME
        records = _request(
            "GET", f"/zones/{quote(settings.CLOUDFLARE_ZONE_ID)}/dns_records",
            params={"name": domain, "per_page": 100},
        )
        payload = {"type": record_type, "name": domain, "content": content, "ttl": 1, "proxied": False, "comment": "Managed by Bilzing CMS for Vercel"}
        matching = next((record for record in records if record["type"] == record_type), None)
        if matching:
            _request("PUT", f"/zones/{quote(settings.CLOUDFLARE_ZONE_ID)}/dns_records/{quote(matching['id'])}", json=payload)
            return {"status": "updated", "zone": zone}
        _request("POST", f"/zones/{quote(settings.CLOUDFLARE_ZONE_ID)}/dns_records", json=payload)
        return {"status": "created", "zone": zone}
    except CloudflareConfigurationError as exc:
        return {"status": "error", "message": str(exc)}


def remove_tenant_domain(domain):
    """Remove only this integration's Vercel DNS record.

    Returns a status dict. Never raises — DNS cleanup is best-effort so that
    Vercel project deletion can still succeed when Cloudflare is misconfigured.
    """
    if not _enabled():
        return {"status": "skipped", "message": "Cloudflare DNS is not configured"}
    try:
        domain = domain.lower().strip().rstrip(".")
        _zone_name(domain)
        records = _request("GET", f"/zones/{quote(settings.CLOUDFLARE_ZONE_ID)}/dns_records", params={"name": domain, "per_page": 100})
        expected = VERCEL_APEX_ADDRESS if domain == settings.CLOUDFLARE_ZONE_NAME.lower().strip(".") else VERCEL_CNAME
        matching = next((record for record in records if record.get("content") == expected), None)
        if not matching:
            return {"status": "absent"}
        _request("DELETE", f"/zones/{quote(settings.CLOUDFLARE_ZONE_ID)}/dns_records/{quote(matching['id'])}")
        return {"status": "deleted"}
    except CloudflareConfigurationError as exc:
        return {"status": "error", "message": str(exc)}
