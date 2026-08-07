import json

import requests
from django.conf import settings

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


def deploy_tenant_admin_to_vercel(
    tenant_key, api_url, theme, module_preset, enabled_modules
):
    if not settings.VERCEL_TOKEN or not settings.ADMIN_PANEL_REPOSITORY:
        raise VercelConfigurationError(
            "VERCEL_TOKEN and ADMIN_PANEL_REPOSITORY are required"
        )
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
    response = requests.post(
        f"{API_ROOT}/v13/deployments",
        headers=_headers(),
        params=_team_params(forceNew="1"),
        json={
            "name": project_name,
            "project": project_id,
            "target": "production",
            "gitSource": {
                "type": "github",
                "repoId": settings.ADMIN_PANEL_REPOSITORY,
                "ref": "main",
            },
            "meta": {"tenantKey": tenant_key},
        },
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()
    url = data.get("url")
    if not url:
        raise RuntimeError("Vercel response did not contain a deployment URL")
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    return {"url": url, "id": data.get("id", ""), "raw": data}
