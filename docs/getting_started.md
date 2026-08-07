# Getting started

## Local development

Copy the local example, then start PostgreSQL, Django, Redis, a Celery worker, and Celery Beat. PostgreSQL holds global data; local tenant content uses SQLite files and filesystem media storage, so R2 and TLS credentials are not needed.

The bundled workspace automatically mounts the sibling `bilzing-cms-admin` checkout read-only. Tenant deployments are disposable copies and never become Git repositories.

```bash
cp env/.env.local.example env/.env.local
docker compose -f local.yml up --build
```

If the canonical admin checkout lives elsewhere, set `ADMIN_PANEL_LOCAL_REPOSITORY_PATH=/absolute/path/to/bilzing-cms-admin` in the shell or the backend root `.env` before starting Compose. Compose resolves this host path before reading `env/.env.local`.

The canonical repository must satisfy [the admin frontend specification](./admin_frontend_template.md). When **Provision admin frontend** is enabled for a new tenant, its local admin is started on the first available port from `3000` through `3099` and the URL is saved on the tenant record.

Previously provisioned local admins restart automatically with the Celery worker. This uses their saved deployment directories and does not resend invitations.

To prepare the test environment:

```bash
cp env/.env.test.example env/.env.test
docker compose -f test.yml up --build --abort-on-container-exit
```

Create the global control-plane administrator:

```bash
docker compose -f local.yml exec web python src/manage.py createsuperuser
```

The API is at `http://localhost:8000`. For host-based tenant discovery locally, map a domain to `127.0.0.1` or send `X-Tenant-Key`.

## Production

Root `.env.example` is production-only. Copy it to `.env`, replace every required placeholder, mount valid TLS certificate files under `certs/`, and start:

```bash
docker compose -f prod.yml up --build -d
docker compose -f prod.yml ps
```

The PostgreSQL password, R2 bucket, Brevo authenticated sender/domain and SMTP credentials, Vercel token, canonical GitHub repository ID, wildcard DNS, and certificate coverage must be configured before startup. Production creates one Vercel project per tenant from that same repository. Do not commit `.env`, tenant SQLite files, database dumps, or TLS keys.
