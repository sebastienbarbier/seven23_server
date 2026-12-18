# Seven23 server

[![Build action badge](https://github.com/sebastienbarbier/seven23_server/actions/workflows/django.yml/badge.svg?branch=main)](https://github.com/sebastienbarbier/seven23_server/actions/) [![Documentation Status](https://readthedocs.org/projects/seven23-server/badge/?version=latest)](https://seven23-server.readthedocs.io/en/latest/?badge=latest) [![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/sebastienbarbier/seven23_server/blob/main/LICENSE)

Fully manual budget app to track your expenses. Completely opensource, with privacy by design: clients encrypt ledger blobs before they are stored. The server keeps account names, emails, and the ledger graph in the clear, and it does not check that a blob is ciphertext.

- [Seven23 official website](https://seven23.io/)
- [Online documentation](https://seven23-server.readthedocs.io/en/latest/)
- API specifications [swagger](https://api.seven23.io/swagger/) and [redoc](https://api.seven23.io/redoc/)
- [Issue tracker](https://github.com/sebastienbarbier/seven23_server/issues)
- [Code repository](https://github.com/sebastienbarbier/seven23_server)
- [Docker images](https://hub.docker.com/r/sebastienbarbier/seven23)

Seven23 server instance is powered by [django](https://www.djangoproject.com/) and [django-rest-framework](https://www.django-rest-framework.org/) to manage and expose a restful API.
**It does not include a user interface**, which is managed as a totally independant project like [seven23_webapp](https://github.com/sebastienbarbier/seven23_webapp).

## Quick start

Requires [uv](https://docs.astral.sh/uv/), **Python 3.12**, and [Dart Sass](https://sass-lang.com/install/) on your PATH (for SCSS; replaces libsass).

Install uv if needed:

```shell
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Install Dart Sass from the [standalone releases](https://github.com/sass/dart-sass/releases) (or see the [installation docs](https://seven23-server.readthedocs.io/en/latest/installation.html)).

See the [uv installation docs](https://docs.astral.sh/uv/getting-started/installation/) for alternative methods (Homebrew, pipx, etc.).

```shell
uv sync
uv run python manage.py migrate
uv run python manage.py loaddata seven23/models/currency/fixtures/initial_data.json
ALLOWED_HOSTS=localhost,127.0.0.1 DEBUG=true uv run python manage.py runserver 127.0.0.1:8000
```

See the [installation docs](https://seven23-server.readthedocs.io/en/latest/installation.html) for details.

## Backend stack (Postgres, Redis, Shellui Identity, Seven23)

Sign-in is a Shellui Identity access token (`Authorization: Bearer`). Both Compose files run only the backend: Postgres, Redis, `shellui/identity-service:0.19.1`, and this server. Details are in the [deployment docs](docs/deployment.md).

Local dev, no `.env` file. Seven23 uses `runserver` with this repo bind-mounted. Identity generates an RS256 key into a volume on first start and prints magic-link mail to its logs.

```shell
docker compose -f docker-compose.dev.yml up --build
```

- Identity: http://127.0.0.1:8010
- Seven23: http://127.0.0.1:8000
- Frontend origin allowed by Seven23: http://localhost:3000

Dev ports bind to `127.0.0.1` only.

Production / self-hosted. `DEBUG=false`, gunicorn, no source mount, secrets from `.env`, explicit CORS origins.

```shell
cp .env.example .env
# Set POSTGRES_PASSWORD, SEVEN23_DB_PASSWORD, IDENTITY_DB_PASSWORD, REDIS_PASSWORD,
# IDENTITY_SECRET_KEY, JWT_PRIVATE_KEY and SEVEN23_SECRET_KEY.
docker compose up --build -d
```

## Commands

```shell
uv sync
ALLOWED_HOSTS=localhost,127.0.0.1 DEBUG=true uv run python manage.py runserver 127.0.0.1:8000
uv run python manage.py test seven23 --settings seven23.settings_tests --parallel auto
uv run python manage.py test seven23.tests.contracts --settings seven23.settings_tests --parallel auto
uv run sphinx-autobuild docs/ docs/_build/html
docker build --pull -t seven23 .
docker run -p 8000:8000 --name seven23 -ti seven23
```
