#!/bin/sh
set -eu

if [ "$(id -u)" = "0" ]; then
    chown -R app:app /app/src/tenants /app/src/static_collected
    exec gosu app "$0" "$@"
fi

cd /app/src
python manage.py migrate --noinput
python manage.py migrate_tenants
python manage.py collectstatic --noinput

exec "$@"
