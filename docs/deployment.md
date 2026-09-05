# Production deployment and CI/CD

## Branch flow

`main` is the protected production branch. Develop on `dev` or a feature
branch, open a pull request, and merge only after checks pass. The backend
workflow deploys only pushes to `main`; it does not create automatic PRs and
does not deploy other branches.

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

On every push to `main`:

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

- validates `prod.yml`;
- builds before downtime;
- runs `check_brevo_delivery` from the new image;
- executes `docker compose down --remove-orphans` without `-v`;
- starts with `up -d --wait`;
- runs Django’s system check;
- prints service state and recent logs on failure.

PostgreSQL, Redis, tenant SQLite, static data, and media volumes survive the
restart.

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
