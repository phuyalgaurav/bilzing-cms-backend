#!/bin/sh

set -o errexit
set -o nounset

cd /app/src

exec /venv/bin/celery -A ${DJANGO_APP_NAME:-config} worker -l info
