#!/bin/sh
set -eu

cd /app/src
python manage.py migrate --noinput
python manage.py migrate_tenants
python manage.py collectstatic --noinput

exec "$@"
