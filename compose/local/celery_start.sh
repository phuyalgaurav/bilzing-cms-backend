#!/bin/sh

set -o errexit
set -o nounset

cd /app/src

uv run celery -A ${DJANGO_APP_NAME:-config} worker -l info
