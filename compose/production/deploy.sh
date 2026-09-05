#!/bin/sh
set -eu

project_directory=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
cd "$project_directory"

compose() {
    docker compose --env-file "${ENV_FILE:-.env}" -f prod.yml "$@"
}

deployment_diagnostics() {
    status=$?
    if [ "$status" -ne 0 ]; then
        echo "Deployment failed. Current service state:" >&2
        compose ps >&2 || true
        compose logs --no-color --tail=200 web celery_worker celery_beat nginx >&2 || true
    fi
    exit "$status"
}
trap deployment_diagnostics EXIT

compose config -q

# Build before stopping the running stack to keep the maintenance window short.
compose build

# Catch invalid Django configuration before interrupting the running application.
compose run --rm --no-deps --entrypoint python web \
    src/manage.py check --deploy

# Prove the new image can authenticate and use its configured Brevo sender from
# this VPS before taking the currently healthy application offline.
compose run --rm --no-deps --entrypoint python web \
    src/manage.py check_brevo_delivery --allow-timeout

# Never delete persistent volumes during a release. Uploaded media stays in R2.
# Stop writers before schema changes, but leave PostgreSQL and Redis running.
compose stop nginx celery_beat celery_worker web
compose up -d --remove-orphans --wait --wait-timeout 300

# Nginx resolves the web container address at startup; recreate it after web.
compose up -d --no-deps --force-recreate nginx
compose exec -T nginx nginx -t

compose exec -T web python src/manage.py check
compose exec -T web python src/manage.py migrate --check

trap - EXIT
echo "Production deployment completed successfully."
