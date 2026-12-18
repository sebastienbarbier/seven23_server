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

## Backend stack

Two Compose files run Postgres, Redis, Shellui Identity (`shellui/identity-service:0.19.1`), and Seven23. They do not start a frontend. Postgres creates the `seven23` database itself and `docker/postgres-init/01-identity-database.sql` creates the `identity` database.

`SHELLUI_ISSUER` is the public URL written into access tokens (`iss`). Seven23 downloads keys from `SHELLUI_JWKS_URL`, which inside Compose is `http://identity:8000/.well-known/jwks.json`. Those two URLs are different on purpose: browsers use the public issuer, and the Seven23 container uses the Docker network for JWKS.

Leave `SHELLUI_COMPANY_ID` empty to accept every access token from that issuer (single-tenant). Set it when several companies share one Identity server. An empty value is not the hosted default: a Seven23 process with the variable unset still expects company `8`.

### Dev mode

No `.env` file. Seven23 runs `runserver` with this repository bind-mounted, `DEBUG=True`, migrations and currency fixtures on startup, and browser origins `http://localhost:3000` and `http://127.0.0.1:3000`. Identity runs with `DEBUG=true`, open CORS, and the console email backend (magic-link messages show in the Identity logs). On first start it writes an RS256 private key into the `identity-dev-keys` volume. That key is not in git. Seven23 only verifies RS256, so Identity must not fall back to HS256.

```shell
docker compose -f docker-compose.dev.yml up --build
```

- Identity: http://localhost:8010
- Seven23: http://localhost:8000

Open `http://localhost:8010/` on an empty database to create the first Identity superuser. `GET http://localhost:8000/api/init` should show `shellui.identity_url` of `http://localhost:8010`, `shellui.company_id` of `null`, and `shellui.admin_url` of `http://localhost:8010/admin/`.

The dev Postgres password is `seven23`. It is only for this local stack.

### Production mode

`docker-compose.yml` sets `DEBUG=false` on Identity and Seven23. Seven23 uses the image entrypoint (migrate, collectstatic, gunicorn) and does not mount the source tree. Every service restarts unless stopped and has a health check. Identity CORS allows an explicit origin list (`CORS_ALLOW_ALL_ORIGINS=false`), not every website. `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, and `CORS_ALLOWED_ORIGINS` come from `.env`.

Copy the example and fill the secrets. The Postgres password must be URL-safe because it is embedded in the database URLs.

```shell
cp .env.example .env
```

Generate an Identity `SECRET_KEY` and `JWT_PRIVATE_KEY` (RS256). Paste them into `.env` as `IDENTITY_SECRET_KEY` and `JWT_PRIVATE_KEY`. Do not wrap the PEM in quotes. Use a different value for `SEVEN23_SECRET_KEY`.

```shell
docker run --rm shellui/identity-service:0.19.1 \
  python manage.py generate_env --host localhost
```

`generate_env` prints an `https://` issuer for that host. The example `.env` uses `http://localhost:8010` so a local trial matches the published port. Set `SHELLUI_ISSUER` to the same string Identity puts in `iss`.

For a local HTTP trial, set `IDENTITY_SECURE_SSL_REDIRECT`, `IDENTITY_SESSION_COOKIE_SECURE`, and `IDENTITY_CSRF_COOKIE_SECURE` to `false`. Behind HTTPS, leave them `true` and set `IDENTITY_ALLOWED_HOSTS`, `IDENTITY_CSRF_TRUSTED_ORIGINS`, `IDENTITY_CORS_ALLOWED_ORIGINS`, `SEVEN23_ALLOWED_HOSTS`, `SEVEN23_CSRF_TRUSTED_ORIGINS`, and `SEVEN23_CORS_ALLOWED_ORIGINS` to your public host. Put SMTP in `IDENTITY_EMAIL_*` (magic links) and `EMAIL_*` (Seven23 mail). Empty `EMAIL_HOST` keeps Seven23 mail in the container logs. Empty `IDENTITY_EMAIL_HOST` means Identity has nowhere to send mail.

```shell
docker compose up --build -d
```

`GET /api/health` on Seven23 and `GET /health/live` on Identity stay unauthenticated. The Identity reference is the [identity-service configuration](https://github.com/shellui/identity-service/blob/main/docs/configuration.md).
