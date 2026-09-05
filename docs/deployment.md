# Production deployment and CI/CD

## Branch flow

`main` is the protected production branch. Develop on `dev` or a feature
branch, open a pull request, and merge only after checks pass. The backend
workflow tests pushes and pull requests to `main` and `dev`, but deploys only
pushes to `main`. Pull requests and `dev` never receive deployment credentials.

## GitHub Actions configuration

Configure secrets or repository variables:

| Name | Value |
| --- | --- |
| `DEPLOYMENT_KEY` | Private SSH key whose public key is in the VPS user’s `authorized_keys`. |
| `VPS_HOST` | Direct hostname/IP only; no scheme, user, slash, or Cloudflare-proxied name. |
| `VPS_USER` | SSH username only, for example `root`. |
| `VPS_PORT` | Optional numeric SSH port, default 22. |
| `VPS_DEPLOY_PATH` | Absolute repository path, for example `/root/bilzing-cms-backend`. |
| `VPS_KNOWN_HOSTS` | Recommended pinned known-host entry. |
| `PRODUCTION_HEALTH_URL` | Optional health URL; defaults to the configured Bilzing health endpoint. |

The key must preserve its complete multiline OpenSSH/PEM formatting. A libcrypto
error indicates malformed key content; `Permission denied (publickey)` means
the parsed key is not authorized for that VPS user.

## Workflow behavior

CI runs these checks before a production release:

1. validate local, test, and production Compose files;
2. build the test image;
3. run the complete backend suite;
4. run Django checks and migration-drift checks;
5. connect to the VPS over pinned SSH;
6. refuse deployment if the production checkout is dirty;
7. fetch and fast-forward `main` to the exact tested SHA;
8. run `compose/production/deploy.sh`;
9. retry the public health endpoint up to twelve times.

The workflow uses a concurrency group without cancelling an in-progress
production release.

## VPS bootstrap

```bash
cd /root
git clone <backend-repository-url> bilzing-cms-backend
cd /root/bilzing-cms-backend
cp .env.example .env
```

Replace all placeholders, install Docker/Compose, mount valid certificates, and
start once manually. The checkout must stay clean; server-specific configuration
belongs in ignored `.env`, certificate mounts, Docker volumes, and GitHub/VPS
secrets—not tracked source files.

## Release script

`compose/production/deploy.sh`:

- validates `prod.yml`, using `${ENV_FILE:-.env}` for both Compose interpolation
  and container configuration;
- builds before downtime;
- runs Django deployment checks from the new image;
- runs `check_brevo_delivery` from the new image;
- stops the application and background writers while keeping PostgreSQL and
  Redis running;
- starts with `up -d --wait --wait-timeout 300`; the web entrypoint migrates
  the control plane and every tenant database before starting Gunicorn;
- recreates Nginx so its upstream resolves the new web container, then checks
  its configuration;
- checks Django and verifies no control-plane migrations remain unapplied;
- prints service state and recent logs on failure.

PostgreSQL, Redis, tenant SQLite, and static volumes survive the restart. Media
objects remain in R2. This is a maintenance-window release, not zero downtime.

## Production configuration and verification

For this installation, configure the VPS environment with:

```dotenv
CMS_BASE_DOMAIN=bilzing.com
PUBLIC_API_URL=https://cms-backend.bilzing.com
SHARED_FRONTEND_BASE_DOMAIN=bilzing.com
SHARED_CONSUMER_CNAME_TARGET=1b524bcf6286c23d.vercel-dns-017.com
SHARED_CONSUMER_REVALIDATE_URL=https://bilzing-cms-consumer.vercel.app/api/revalidate
CSRF_TRUSTED_ORIGINS=https://cms-backend.bilzing.com
```

Set `SHARED_CONSUMER_REVALIDATE_SECRET` to the consumer's
`CACHE_REVALIDATE_SECRET`; do not put the secret in source control. Keep existing
database, SMTP, R2 and TLS credentials. Back up PostgreSQL, tenant SQLite files
and media together before migrations, and test restoration. A database-only
backup does not include tenant content. Quiesce writers or use SQLite's backup
API; copying an active SQLite file without its WAL is not a safe backup.

After release, review the shared-domain backfill in
[Shared runtimes](shared_runtime_frontends.md), then verify a known active tenant:

```bash
curl --fail https://cms-backend.bilzing.com/health/
curl --fail 'https://cms-backend.bilzing.com/api/v1/public/site-manifest/?hostname=TENANT.demo.bilzing.com'
docker compose -f prod.yml ps
docker compose -f prod.yml logs --tail=200 web celery_worker celery_beat nginx
```

Replace `TENANT` with an actual tenant slug. The health route is a liveness
check; it does not prove tenant resolution, sign-in, uploads or email delivery.
Verify those workflows before calling the production cutover complete.

## Shared frontend deployments

Deploy `bilzing-cms-admin` once and attach the wildcard
`*.admin.<SHARED_FRONTEND_BASE_DOMAIN>`. Deploy `bilzing-cms-consumer` once and
attach `*.demo.<SHARED_FRONTEND_BASE_DOMAIN>` plus verified customer domains.
Creating a tenant only adds database records for those shared runtimes; it does
not call Vercel, create a project, copy a repository, or mutate DNS.

## Rollback

The deployment script fast-forwards to a tested SHA and has no automatic code
rollback. To roll back, create/revert through the protected Git flow so CI tests
and deploys the rollback commit. Do not manually reset the production checkout
or edit tracked files on the VPS.
