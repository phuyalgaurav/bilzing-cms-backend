#!/bin/sh
set -euo pipefail

python -m coverage run --omit="*/migrations/*,*/templates/*" src/manage.py test
python -m coverage report -m