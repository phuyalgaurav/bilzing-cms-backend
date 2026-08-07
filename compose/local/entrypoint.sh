#!/bin/sh
set -euo pipefail

python src/manage.py migrate
python src/manage.py migrate_tenants

exec python src/manage.py runserver 0.0.0.0:8000
