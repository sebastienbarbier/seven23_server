#!/bin/sh
set -e

# Ensure deps are present when the image is bind-mounted over /app without a prebuilt venv.
if [ ! -x /opt/venv/bin/python ] || [ ! -f /opt/venv/bin/gunicorn ]; then
  echo "Virtualenv missing or incomplete; installing with uv..."
  uv sync --frozen --no-dev --no-install-project
fi

if [ -z "$SECRET_KEY" ]; then
  echo "WARNING: No SECRET_KEY set. Please generate one and export it as SECRET_KEY env variable."
  export SECRET_KEY=$(tr -dc 'a-z0-9!@#$%^&*(-_=+)' < /dev/urandom | head -c50)
  echo "Temporary one created. This will be lost on restart and deprecate all open session forcing user to reload."
fi

# Compose interpolates an omitted SHELLUI_COMPANY_ID as an empty string, which
# would turn the company filter off. Drop a blank value so settings.py keeps
# the hosted default of 8. Single-tenant stacks set SHELLUI_COMPANY_ID=none.
if [ -z "${SHELLUI_COMPANY_ID:-}" ]; then
  unset SHELLUI_COMPANY_ID
fi

export COMPRESS_OFFLINE=True

python manage.py compilescss
python manage.py collectstatic --noinput
python manage.py migrate
python manage.py loaddata seven23/models/currency/fixtures/initial_data.json

exec gunicorn seven23.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 3
