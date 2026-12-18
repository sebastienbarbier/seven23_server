# Deployment

Self-hosted instance are a big part of this project, and we want to make it as easy as possible to deploy your own instance.

(docker_deployment)=

## Using Docker

A docker image is available within hub.docker.com on the [sebastienbarbier/seven23](https://hub.docker.com/r/sebastienbarbier/seven23) repository.

Pull the image using
```shell
docker run -p 8000:8000 -ti sebastienbarbier/seven23
```

It will use by default a locally stored sqlite instance. and exposing directly to port 8000. To customize those settings, it is recommand to use a docker-compose.yml file and override env vars as describe in the following configurations section.

## Command tools

If for any reason you do not want to use our docker instance, code can run directly on any server with [uv](https://docs.astral.sh/uv/). After `uv sync`, initialise the instance with:

```shell
uv run python manage.py test seven23 --settings seven23.settings_tests --parallel auto
uv run python manage.py migrate
uv run python manage.py collectstatic --no-input
uv run python manage.py loaddata seven23/models/currency/fixtures/initial_data.json
```

## Configuration

Deployed instance will access environment variables to configure itself. Should be done before any deployment.

```shell
DATABASE_URL            = postgresql://username:password@url:port/db
SECRET_KEY              = YOUR_SECRET_KEY
ALLOW_ACCOUNT_CREATION  = false
AWS_ACCESS_KEY_ID       = YOUR_AWS_ACCESS_KEY_ID
AWS_S3_CUSTOM_DOMAIN    = YOUR_AWS_S3_CUSTOM_DOMAIN
AWS_SECRET_ACCESS_KEY   = YOUR_AWS_SECRET_ACCESS_KEY
AWS_STORAGE_BUCKET_NAME = YOUR_AWS_STORAGE_BUCKET_NAME
CONTACT_EMAIL           = admin@seven23.io
EMAIL_HOST              = YOUR_EMAIL_HOST
EMAIL_HOST_USER         = YOUR_EMAIL_USER
EMAIL_HOST_PASSWORD     = YOUR_EMAIL_PASSWORD
MAIL_USE_TLS            = false
EMAIL_PORT              = 25
DEBUG                   = false
SHELLUI_ISSUER          = https://id.eu.shellui.com
SHELLUI_AUDIENCE        = shellui
SHELLUI_COMPANY_ID      = 8
SHELLUI_JWKS_URL        = https://id.eu.shellui.com/.well-known/jwks.json
SHELLUI_ADMIN_URL       = https://admin.shellui.com
```

## Self-host Seven23 with Shellui Identity

The repository root `docker-compose.yml` runs four services:

- **postgres** (`postgres:16-alpine`): database `seven23` for this server, and database `identity` created by `docker/postgres-init/01-identity-database.sql`
- **redis** (`redis:8-alpine`): required by Identity when `DEBUG=false` (rate limits, token denylist, scheduled jobs)
- **identity** (`shellui/identity-service:0.19.1` on Docker Hub): Shellui Identity. This is the published image. It listens on port 8000 inside the network and is published on port 8010 by default
- **seven23**: this server, built from the local Dockerfile and published on port 8000

Copy the example environment and fill the secrets. The Postgres password must be URL-safe because it is embedded in the database URLs.

```shell
cp .env.example .env
```

Generate an Identity `SECRET_KEY` and `JWT_PRIVATE_KEY` (RS256). Paste the values into `.env` as `IDENTITY_SECRET_KEY` and `JWT_PRIVATE_KEY`. Do not wrap the PEM in quotes. A separate `SEVEN23_SECRET_KEY` is required. Do not reuse the Identity secret.

```shell
docker run --rm shellui/identity-service:0.19.1 \
  python manage.py generate_env --host localhost
```

`generate_env` prints an `https://` issuer for that host. This Compose file expects the public issuer to be `http://localhost:8010`, which is the default of `SHELLUI_ISSUER` in `.env.example`. Set Identity `JWT_ISSUER` (the compose variable `SHELLUI_ISSUER`) to that same URL. Tokens put it in the `iss` claim, and Seven23 rejects anything else.

Start the stack:

```shell
docker compose up --build
```

Then:

1. Open `http://localhost:8010/`. On an empty Identity database the page asks for the first superuser.
2. Create a company in Identity if you want one. Leave `SHELLUI_COMPANY_ID` empty to accept every access token from this issuer (single-tenant). Set it to the company id when several companies share the Identity server. An empty value is not the hosted default: a Seven23 process with the variable unset still expects company `8`.
3. Confirm `GET http://localhost:8000/api/init` returns `shellui.identity_url` of `http://localhost:8010`, `shellui.company_id` of `null` when the filter is off, and `shellui.admin_url` of `http://localhost:8010/admin/`.
4. Sign in through Identity and call Seven23 with `Authorization: Bearer <access token>`.

Seven23 downloads keys from `http://identity:8000/.well-known/jwks.json` (`SHELLUI_JWKS_URL`). That hostname only exists on the Compose network. Browsers and the `iss` claim keep using `SHELLUI_ISSUER`. If you put Identity on a public hostname, set `SHELLUI_ISSUER`, `IDENTITY_ALLOWED_HOSTS`, `IDENTITY_CSRF_TRUSTED_ORIGINS` and `SHELLUI_ADMIN_URL` together, and keep `SHELLUI_JWKS_URL` on a URL the Seven23 container can reach.

Identity's required production settings are `SECRET_KEY`, `JWT_PRIVATE_KEY`, `JWT_ISSUER`, `JWT_AUDIENCE`, `REDIS_URL`, `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`. The Compose file sets them. Magic-link mail goes to the Identity container logs (`EMAIL_BACKEND=console`). Point Identity at real SMTP with its own `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` and `DEFAULT_FROM_EMAIL` when you leave the laptop. The full Identity reference is the [identity-service configuration](https://github.com/shellui/identity-service/blob/main/docs/configuration.md).

`GET /api/health` on Seven23 and `GET /health/live` on Identity stay unauthenticated. Both images ship a Docker `HEALTHCHECK`.
