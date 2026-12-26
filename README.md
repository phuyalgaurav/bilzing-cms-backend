# Bilzing CMS

Bilzing runs multiple websites from one Django backend. Each tenant gets its own content database, domains and set of modules. A shared Next.js frontend reads a site manifest to decide what to render for each domain.

[Editorial dashboard](https://github.com/phuyalgaurav/bilzing-cms-admin) · [Public frontend](https://github.com/phuyalgaurav/bilzing-cms-consumer) · [Example sites](src/apps/tenants/management/commands/type_demo_content.py)

## From an edit to a public page

Consider two fictional sites in the fixtures. Juniper Learning House needs to help families explore the school. Alder & Vale Legal needs to explain its practice areas. Both use the same rendering code. The interesting part is deciding which content and features each request can see.

1. **Identify the site.** [Middleware](src/apps/tenants/middleware.py) resolves the tenant from a registered domain or internal header. The [database router](src/apps/tenants/router.py) uses that context to direct tenant data access.
2. **Edit the content.** An editor works in the dashboard. Django checks [permissions](src/apps/cms/permissions.py) and handles [module operations](src/apps/cms/module_api.py) for that tenant.
3. **Publish the page.** The [manifest builder](src/apps/tenants/site_manifest.py) assembles page paths, sections and navigation. [Public feature rules](src/apps/cms/public_site.py) determine which resources the frontend can expose.
4. **Render the result.** The public frontend reads the manifest and renders the matching experience. [Cache invalidation](src/apps/tenants/cache_invalidation.py) keeps site changes scoped to the tenant.

## Run locally

Use Docker Compose with the development settings in `env/.env.local`. The stack runs Django, PostgreSQL 17, Redis and Celery. Leave the first command running and use a second terminal for the checks.

```sh
docker compose -f local.yml up --build
```

```sh
curl -fsS http://localhost:8000/health/
docker compose -f local.yml exec web python src/manage.py createsuperuser
docker compose -f local.yml exec web python src/manage.py seed_type_demo_sites --only school --dry-run
```

The [web entrypoint](compose/local/entrypoint.sh) applies the shared and tenant migrations at startup. On an existing database, skip user creation and pass `--owner-email` with an active CMS user’s email if there are multiple admins. The dry run previews provisioning. To explore the frontend without creating a tenant, use the [local mock server](https://github.com/phuyalgaurav/bilzing-cms-consumer#readme).

## Tests worth reading

- [Tenant fixtures](src/apps/tenants/test_type_demo_sites.py) cover the rules for provisioning fictional sites.
- [Public resource contracts](src/apps/cms/test_public_resource_contracts.py) show what the public API returns to the renderer.
