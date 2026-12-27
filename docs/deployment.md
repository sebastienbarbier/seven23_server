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

## Upgrading from 1.x

1. Back up the database.
2. Set `ALLOWED_HOSTS` (include `127.0.0.1` for the container health check) and `CORS_ALLOWED_ORIGINS`. 1.x accepted every host and origin. 2.x refuses all of them when these are unset.
3. Deploy 2.x. Migrations run at startup.
4. Link staff accounts with `python manage.py link_shellui_user <username> --sub <Shellui user id>`.

On PostgreSQL the 1.x login tables are kept, so the 1.x image still starts on the upgraded database. A user who already converted their data to a vault cannot read it from 1.x. On other databases the tables are dropped, and going back needs the backup.

## Backend stack

Two Compose files run Postgres, Redis, Shellui Identity (`shellui/identity-service:0.19.1`), and Seven23. They do not start a frontend. Postgres creates the `seven23` database itself. `docker/postgres-init/01-identity-database.sh` creates the `identity` database and two login roles: `seven23_app` connects only to `seven23`, and `identity_app` connects only to `identity`. The `POSTGRES_USER` superuser is not used in either application URL. Redis requires a password and is not published on the host.

`SHELLUI_ISSUER` is the public URL written into access tokens (`iss`). Seven23 downloads keys from `SHELLUI_JWKS_URL`, which inside Compose is `http://identity:8000/.well-known/jwks.json`. Those two URLs are different on purpose: browsers use the public issuer, and the Seven23 container uses the Docker network for JWKS. That download does not follow redirects.

A missing or blank `SHELLUI_COMPANY_ID` means company `8`. The production entrypoint drops a blank value so Compose cannot turn the filter off by accident. Set `SHELLUI_COMPANY_ID=none` only for a single-tenant private issuer. `none` refuses to start when `SHELLUI_ISSUER` is a public `*.shellui.com` host, including `https://id.eu.shellui.com`. Hosted EU uses `8`.

### Dev mode

No `.env` file. Published ports bind `127.0.0.1` only. Do not point this file at a public interface. Seven23 runs `runserver` with this repository bind-mounted, `DEBUG=True`, migrations and currency fixtures on startup, and browser origins `http://localhost:3000` and `http://127.0.0.1:3000`. Identity runs with `DEBUG=true`, open CORS, and the console email backend (magic-link messages show in the Identity logs). On first start it writes an RS256 private key into the `identity-dev-keys` volume. That key is not in git. Seven23 only verifies RS256, so Identity must not fall back to HS256. `SHELLUI_COMPANY_ID` is `none` because this Identity is single-tenant.

```shell
docker compose -f docker-compose.dev.yml up --build
```

- Identity: http://127.0.0.1:8010
- Seven23: http://127.0.0.1:8000

Open `http://127.0.0.1:8010/` on an empty database to create the first Identity superuser. `GET http://127.0.0.1:8000/api/init` should show `shellui.identity_url` of `http://localhost:8010`, `shellui.company_id` of `null`, and `shellui.admin_url` of `http://localhost:8010/admin/`.

The dev Postgres superuser password is `seven23`. The application roles use `seven23-app` and `identity-app`. Redis uses `seven23`. Those values are only for this local stack. The Seven23 operator is still `python manage.py createsuperuser`. The homepage does not create one.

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

Published ports bind `127.0.0.1`. Set `SEVEN23_BIND` or `IDENTITY_BIND` to `0.0.0.0` only when a proxy you control should reach them on another interface, or when you mean the port to be public.

For a local HTTP trial, set `IDENTITY_SECURE_SSL_REDIRECT`, `IDENTITY_SESSION_COOKIE_SECURE`, `IDENTITY_CSRF_COOKIE_SECURE`, `SEVEN23_SECURE_SSL_REDIRECT`, `SEVEN23_SESSION_COOKIE_SECURE`, and `SEVEN23_CSRF_COOKIE_SECURE` to `false`, and set `SEVEN23_HSTS_SECONDS` to `0`. Behind HTTPS, leave them at their defaults and set `IDENTITY_ALLOWED_HOSTS`, `IDENTITY_CSRF_TRUSTED_ORIGINS`, `IDENTITY_CORS_ALLOWED_ORIGINS`, `SEVEN23_ALLOWED_HOSTS`, `SEVEN23_CSRF_TRUSTED_ORIGINS`, and `SEVEN23_CORS_ALLOWED_ORIGINS` to your public host. Put SMTP in `IDENTITY_EMAIL_*` (magic links) and `EMAIL_*` (Seven23 mail). Empty `EMAIL_HOST` discards Seven23 mail. It is not written to the container logs. Empty `IDENTITY_EMAIL_HOST` means Identity has nowhere to send mail. Set `SEVEN23_DB_PASSWORD`, `IDENTITY_DB_PASSWORD`, and `REDIS_PASSWORD` as well as `POSTGRES_PASSWORD`. The database and Redis passwords must be URL-safe.

```shell
docker compose up --build -d
```

`GET /api/health` on Seven23 and `GET /health/live` on Identity stay unauthenticated. The Identity reference is the [identity-service configuration](https://github.com/shellui/identity-service/blob/main/docs/configuration.md).
