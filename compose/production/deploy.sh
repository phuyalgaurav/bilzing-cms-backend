#!/bin/sh
set -eu

project_directory=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
cd "$project_directory"

compose() {
    docker compose -f prod.yml "$@"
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

# Prove the new image can authenticate and use its configured Brevo sender from
# this VPS before taking the currently healthy application offline.
compose run --rm --no-deps --entrypoint python web \
    src/manage.py check_brevo_delivery --allow-timeout

# Never pass -v here: PostgreSQL, Redis, tenant databases, static files, and
# uploaded media are stored in named volumes that must survive deployments.
compose down --remove-orphans
compose up -d --remove-orphans --wait

compose exec -T web python src/manage.py check

trap - EXIT
echo "Production deployment completed successfully."
