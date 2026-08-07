#!/bin/sh

set -o errexit
set -o nounset

cd /app/src

/venv/bin/python manage.py restore_local_admins
exec /venv/bin/celery -A ${DJANGO_APP_NAME:-config} worker -l info
