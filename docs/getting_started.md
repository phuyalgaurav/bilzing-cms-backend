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

Previously provisioned local admins restart automatically with the Celery worker. This uses their saved deployment directories and sends no owner email.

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

### Automatic production deployment

`main` is the protected production branch and `dev` is the development branch.
Changes must reach `main` through a pull request from `dev`; direct pushes to
`main` are blocked. `.github/workflows/ci-deploy.yml` runs only after commits
land on `main`. After a successful build, it connects to the VPS and deploys
the exact commit that passed CI. Pull requests and pushes to other branches
never deploy.
Configure these GitHub Actions secrets or repository variables:

| Name | Purpose |
| --- | --- |
| `DEPLOYMENT_KEY` | Private SSH key accepted by the VPS. `VPS_SSH_PRIVATE_KEY` and `SSH_PRIVATE_KEY` are supported as fallbacks. |
| `VPS_HOST` | Direct VPS hostname or IP address only. Do not include `https://`, a username, or a Cloudflare-proxied hostname. |
| `VPS_USER` | SSH username only, such as `root`. Do not use `root@host` or `/root`. |
| `VPS_DEPLOY_PATH` | Absolute path to the backend checkout containing `prod.yml`. |
| `VPS_PORT` | Optional SSH port; defaults to `22`. |
| `VPS_KNOWN_HOSTS` | Recommended pinned `known_hosts` entry for the VPS. When absent, the workflow obtains it with `ssh-keyscan`. |

The optional `PRODUCTION_HEALTH_URL` repository variable defaults to
`https://cms-backend.bilzing.com/health/`. Deployments refuse to overwrite a
dirty VPS checkout, fast-forward `main` to the tested commit, build before the
maintenance window, verify Brevo SMTP authentication and sender acceptance from
the VPS, restart Compose without deleting volumes, run Django's system check,
and verify the public health endpoint.

The PostgreSQL password, R2 bucket, Brevo authenticated sender/domain and SMTP credentials, Vercel token, canonical GitHub repository ID, wildcard DNS, and certificate coverage must be configured before startup. Production creates one Vercel project per tenant from that same repository. Do not commit `.env`, tenant SQLite files, database dumps, or TLS keys.
