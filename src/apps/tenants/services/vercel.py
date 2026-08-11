import json

import requests
from django.conf import settings

from .cloudflare import configure_tenant_domain, remove_tenant_domain

API_ROOT = "https://api.vercel.com"


class VercelConfigurationError(RuntimeError):
    pass


def _headers():
    return {
        "Authorization": f"Bearer {settings.VERCEL_TOKEN}",
        "Content-Type": "application/json",
    }


def _team_params(**extra):
    params = dict(extra)
    if settings.VERCEL_TEAM_ID:
        params["teamId"] = settings.VERCEL_TEAM_ID
    return params


def _github_repository_id():
    """Return the GitHub numeric ID accepted by Vercel's gitSource API."""
    repository_id = str(settings.ADMIN_PANEL_REPOSITORY).strip()
    if not repository_id.isdecimal():
        raise VercelConfigurationError(
            "ADMIN_PANEL_REPOSITORY must be the numeric GitHub repository ID "
            "for the tenant-admin source repository, not its URL or owner/name. "
            "For phuyalgaurav/bilzing-cms-admin, set it to 1326453179."
        )
    return repository_id


def _git_source_error(response):
    detail = response.text[:500]
    if response.status_code == 400 and "incorrect_git_source_info" in detail:
        return (
            "Vercel cannot access the configured GitHub repository. Confirm that "
            "ADMIN_PANEL_REPOSITORY is its numeric GitHub ID and that the Vercel "
            "GitHub App installed for the VERCEL_TEAM_ID has access to that "
            "repository."
        )
    return f"Vercel deployment failed ({response.status_code}): {detail}"


def _ensure_project(project_name):
    response = requests.get(
        f"{API_ROOT}/v9/projects/{project_name}",
        headers=_headers(),
        params=_team_params(),
        timeout=30,
    )
    if response.status_code == 404:
        response = requests.post(
            f"{API_ROOT}/v11/projects",
            headers=_headers(),
            params=_team_params(),
            json={"name": project_name, "framework": "nextjs"},
            timeout=30,
        )
    response.raise_for_status()
    return response.json()


def _upsert_environment(project_id, environment):
    payload = [
        {
            "key": key,
            "value": value,
            "type": "plain",
            "target": ["production", "preview"],
        }
        for key, value in environment.items()
    ]
    response = requests.post(
        f"{API_ROOT}/v10/projects/{project_id}/env",
        headers=_headers(),
        params=_team_params(upsert="true"),
        json=payload,
        timeout=30,
    )
    response.raise_for_status()


def _add_project_domain(project_id, domain):
    response = requests.post(
        f"{API_ROOT}/v10/projects/{project_id}/domains",
        headers=_headers(),
        params=_team_params(),
        json={"name": domain},
        timeout=30,
    )
    # Vercel returns a conflict if the domain is already attached to this project.
    if response.status_code not in (200, 201, 409):
        response.raise_for_status()
    return response.json() if response.content else {}


def _remove_project_domain(project_name, domain):
    """Detach the hostname before deleting its Vercel project."""
    response = requests.delete(
        f"{API_ROOT}/v9/projects/{project_name}/domains/{domain}",
        headers=_headers(),
        params=_team_params(),
        timeout=30,
    )
    if response.status_code not in (200, 204, 404):
        response.raise_for_status()
    return "absent" if response.status_code == 404 else "deleted"


def deploy_tenant_admin_to_vercel(
    tenant_key, api_url, theme, module_preset, enabled_modules, domain
):
    if not settings.VERCEL_TOKEN or not settings.ADMIN_PANEL_REPOSITORY:
        raise VercelConfigurationError(
            "VERCEL_TOKEN and ADMIN_PANEL_REPOSITORY are required"
        )
    repository_id = _github_repository_id()
    project_name = f"{settings.VERCEL_PROJECT_PREFIX}-{tenant_key}"[:100]
    project = _ensure_project(project_name)
    project_id = project.get("id") or project_name
    _upsert_environment(
        project_id,
        {
            "NEXT_PUBLIC_TENANT_KEY": tenant_key,
            "NEXT_PUBLIC_API_URL": api_url,
            "NEXT_PUBLIC_ADMIN_THEME": json.dumps(
                theme or {}, separators=(",", ":"), sort_keys=True
            ),
            "NEXT_PUBLIC_MODULE_PRESET": module_preset,
            "NEXT_PUBLIC_ENABLED_MODULES": json.dumps(
                enabled_modules, separators=(",", ":")
            ),
        },
    )
    _add_project_domain(project_id, domain)
    response = requests.post(
        f"{API_ROOT}/v13/deployments",
        headers=_headers(),
        params=_team_params(forceNew="1", skipAutoDetectionConfirmation="1"),
        json={
            "name": project_name,
            "project": project_id,
            "target": "production",
            "gitSource": {
                "type": "github",
                "repoId": repository_id,
                "ref": "main",
            },
            "meta": {"tenantKey": tenant_key},
        },
        timeout=30,
    )
    if not response.ok:
        raise VercelConfigurationError(_git_source_error(response))
    data = response.json()
    deployment_url = data.get("url")
    if not deployment_url:
        raise RuntimeError("Vercel response did not contain a deployment URL")
    if not deployment_url.startswith(("http://", "https://")):
        deployment_url = f"https://{deployment_url}"

    # Do not mutate public DNS until Vercel has accepted and created the
    # deployment. A bad Git source must never leave an orphaned DNS record.
    dns = configure_tenant_domain(domain)
    if dns["status"] == "error":
        raise VercelConfigurationError(
            f"Cloudflare DNS setup for {domain} failed: {dns['message']}"
        )

    # The generated Vercel URL is an implementation detail. Once the managed
    # Cloudflare record exists, tenant links and CORS must use the branded URL.
    custom_domain_ready = dns["status"] in {"created", "updated"}
    url = f"https://{domain}" if custom_domain_ready else deployment_url
    return {
        "url": url,
        "deployment_url": deployment_url,
        "domain": domain,
        "dns": dns,
        "id": data.get("id", ""),
        "raw": data,
    }


def delete_tenant_admin_from_vercel(tenant_key, domain):
    """Detach the custom domain, remove the project, then remove managed DNS."""
    if not settings.VERCEL_TOKEN:
        raise VercelConfigurationError("VERCEL_TOKEN is required")
    project_name = f"{settings.VERCEL_PROJECT_PREFIX}-{tenant_key}"[:100]
    domain_status = _remove_project_domain(project_name, domain)
    response = requests.delete(
        f"{API_ROOT}/v9/projects/{project_name}",
        headers=_headers(),
        params=_team_params(),
        timeout=30,
    )
    if response.status_code != 404:
        response.raise_for_status()
    dns = remove_tenant_domain(domain)
    if dns["status"] == "error":
        raise VercelConfigurationError(
            f"Cloudflare DNS cleanup for {domain} failed: {dns['message']}"
        )
    return {
        "provider": "vercel",
        "project": "absent" if response.status_code == 404 else "deleted",
        "domain": domain_status,
        "dns": dns,
    }


def remove_tenant_admin_domain_from_vercel(tenant_key, domain):
    """Remove an old branded hostname without deleting the tenant project."""
    project_name = f"{settings.VERCEL_PROJECT_PREFIX}-{tenant_key}"[:100]
    domain_status = _remove_project_domain(project_name, domain)
    dns = remove_tenant_domain(domain)
    if dns["status"] == "error":
        raise VercelConfigurationError(
            f"Cloudflare DNS cleanup for {domain} failed: {dns['message']}"
        )
    return {"domain": domain_status, "dns": dns}
