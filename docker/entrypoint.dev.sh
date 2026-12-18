#!/bin/sh
# Local Compose only. The production image entrypoint stays on gunicorn.
set -e
cd /app

python manage.py migrate --noinput
python manage.py loaddata seven23/models/currency/fixtures/initial_data.json

exec python manage.py runserver 0.0.0.0:8000
