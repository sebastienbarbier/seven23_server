# Change Log

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](http://keepachangelog.com/)
and this project adheres to [Semantic Versioning](http://semver.org/).

## [Unreleased]

### 🛠 Improvements

- Run the server on **Python 3.14**. The Docker base image is `python:3.14-slim-bookworm`. `.python-version`, `pyproject.toml`, `uv.lock`, GitHub Actions, Read the Docs, and the install docs match that version

## [2.0.1] - 2026-12-27

### 🐛 Bug Fixes

- The server starts again when `SENTRY_DSN` is set. 2.0.0 stopped at startup with `Unknown option 'send_default_pii'`, an option that sentry-sdk 3 removed

### 🔒 Security

- Error reports to Sentry leave out the user, IP address, cookies, request bodies, query strings, database queries, and local variables. sentry-sdk 3 collects them by default, and 1.7.0 and 1.7.1 used those defaults

## [2.0.0] - 2026-12-27

### ✨ Feature

- Add a zero-knowledge vault API. `GET /api/v1/vault/` lists wrapped key slots. `POST /api/v1/vault/slots/` stores a slot of kind `passkey_prf`, `passphrase` or `recovery_key`. `DELETE /api/v1/vault/slots/<id>/` removes one slot owned by the caller and rejects deletion of the last slot. The server stores salt, iv, wrapped key and optional KDF parameters. It refuses a plaintext `cipher` and does not keep a column for one
- Add `docker-compose.dev.yml` (no `.env`, `runserver`, bind-mounted source, Identity RS256 key generated into a volume) and a production `docker-compose.yml` (`DEBUG=false`, gunicorn, required secrets, health checks, explicit CORS origins) for Postgres, Redis, Shellui Identity (`shellui/identity-service:0.19.1`) and Seven23
- Add `POST /api/v1/vault/migrate/`. It stores the first vault key slot and all re-encrypted data of a v1 user in one transaction, and refuses the request when the data changed since the client read it. An interrupted migration no longer leaves data locked with a lost key
- Add `python manage.py link_shellui_user <username> --sub <id>` to link a Shellui user to an existing account, for staff accounts and changed email addresses

### 🚨 Changed

- **Breaking:** replace username, password and DRF token login with Shellui Identity Bearer JWTs. `GET /api/init` now returns `version` as `"2.0.0"`, `api_version` as `[2, 0, 0]`, and `shellui` with `identity_url`, `company_id` and `admin_url`
- Hosted EU defaults are issuer `https://id.eu.shellui.com`, audience `shellui`, company id `8`, JWKS `<issuer>/.well-known/jwks.json`, and admin URL `https://admin.shellui.com`. Override `SHELLUI_ISSUER`, `SHELLUI_AUDIENCE`, `SHELLUI_COMPANY_ID`, `SHELLUI_JWKS_URL` and `SHELLUI_ADMIN_URL` for a self-hosted Identity server. A missing or blank `SHELLUI_COMPANY_ID` means company `8`. `none` turns the company check off for a private issuer and returns `company_id: null`. `none` refuses to start when the issuer is a public `*.shellui.com` host
- Access tokens must be RS256 with `iss`, `aud`, `exp`, `iat`, `jti`, `sub` and `token_type` `access`. Signing keys are cached and refreshed when a `kid` is unknown. `company_id` matches as an integer or a numeric string (`8` and `"8"`)
- The first accepted token for an `(issuer, sub)` pair links a v1 user when `email_verified` is true and exactly one unlinked, non-staff user has the same email, ignoring case. Several adoptable users with that email are rejected. Otherwise a new user is created, with the token email, a generated username, and no usable password. Operators are not adopted by email
- `GET` and `PATCH /api/v1/user/` return `id`, `email`, `first_name`, `avatar`, `auto_sync`, `key_verified`, `social_networks`, `shellui_is_company_owner`, `shellui_is_staff` and `has_vault`. The `shellui_*` flags repeat token `user_metadata` and are not Django staff. `PATCH` updates `first_name`, `avatar`, `auto_sync`, `key_verified`, and `social_networks` on the signed-in user. `key_verified` is a top-level boolean. Email is read-only
- `DELETE /api/v1/user/delete` and `DELETE /api/v1/user/` delete the local account and cascaded Seven23 data when the access token has a recent `auth_time`. A password is not required
- On PostgreSQL the upgrade keeps the 1.x login tables, so the 1.x image can start again if the upgrade is rolled back. Deleting a user still removes their rows
- When several 1.x users share a verified email, the only one that owns accounts is linked. Sign-in is still refused when none or several do
- Sign-in with an unverified email is refused when a 1.x user with that email owns accounts. It used to create a new empty account, which looked like lost data

### 🗑 Removed

- Remove `POST /api/api-token-auth`, `/api/v1/rest-auth/` (login, logout, registration, password reset, password change, user details), `/api/v1/users/token`, `/api/v1/users/email` and the allauth HTML routes
- Remove `django-allauth`, `dj-rest-auth`, `drf-writable-nested` and DRF `TokenAuthentication`. Django admin and `createsuperuser` stay on session authentication

### 🐛 Bug Fixes

- Repair PostgreSQL id sequences that are behind the data, as in a database copied row by row. The upgrade from 1.x stopped with `duplicate key value violates unique constraint "django_content_type_pkey"`, and creating records failed whenever an id was already used
- Failed sign-ins from one client no longer block the others behind a reverse proxy. The failure limit now applies to bad tokens only, and expired tokens are not counted
- Accept request bodies up to 32 MB (`DATA_UPLOAD_MAX_MEMORY_SIZE`), so a large account can be migrated or imported

### 🔒 Security

- New API users have no Seven23 password. A v1 email is linked only when `email_verified` is true, the unlinked match is unique, and the local user is not staff or a superuser. A missing verification claim creates a new user and does not adopt an existing one. Staff and superusers are never adopted by email. A concurrent one-to-one conflict returns 401
- Access tokens longer than 15 minutes are rejected. Account deletion, and deletion of a vault recovery key or the penultimate vault slot, require `auth_time` within five minutes
- Categories, changes, and debits/credits can be written only on accounts the caller owns or is a guest of with permission `W`. A guest with `R` can read and cannot write
- The homepage does not create a superuser. Use `createsuperuser`. CSRF middleware is enabled. Password validators apply to operator passwords
- `ALLOWED_HOSTS` and CORS default to deny. `SecurityMiddleware` sends nosniff, and secure session cookies and HSTS default on when `DEBUG` is false
- Failed bearer attempts are rate-limited per IP. Vault writes and account deletion have tighter limits. JWKS fetches do not follow redirects, cap the body, and do not refetch a fresh cache for an unknown `kid`
- Vault slots are capped at eight per user, with length limits on salt, iv, wrapped key, credential id, and KDF parameters. The last-slot delete runs in a transaction and takes a row lock when the database supports it
- `GET /api/v1/user/` reports Identity metadata as `shellui_is_staff` and `shellui_is_company_owner`. Those fields are display hints, not Django staff. `key_verified` stays writable by the signed-in user so a saved recovery key can clear the client reminder
- Terms HTML is sanitized. Swagger, Redoc, and the schema require a Django staff session unless `DEBUG` is true. Admin forms omit `blob`, `preferences`, `social_networks`, and wrapped vault keys
- Production Compose keeps company `8` when `SHELLUI_COMPANY_ID` is blank, splits the Postgres login roles, sets a Redis password, marks Seven23 cookies secure, and publishes ports on `127.0.0.1`. Dev Compose publishes on `127.0.0.1` as well
- Vault key material is wrapped by the client. Requests that include `cipher` are rejected and the value is not stored

## [1.7.1] - 2026-12-17

### ✨ Feature

- Add a Docker **HEALTHCHECK** to the image, so Docker and Coolify report the container as healthy or unhealthy instead of unknown
- Add **`GET /api/health`**, an unauthenticated endpoint that returns `{"status": "ok"}` when the database answers and 503 otherwise. Like the other API routes, it returns 503 in maintenance mode

## [1.7.0] - 2026-12-17

### ✨ Feature

- Add API **JSON contract tests** under `seven23/tests/contracts/v1/`, tied to `API_VERSION`

### 🛠 Improvements

- Run the test suite with ``--parallel auto`` (local docs and GitHub Actions CI)
- Update **all dependencies** to their latest versions, including Django from 6.0.7 to 6.1.4, djangorestframework from 3.17.1 to 3.18.3, django-allauth from 65.18.0 to 65.23.1, stripe from 15.4.0 to 17.1.0, sentry-sdk from 2.66.1 to 3.1.0 and gunicorn from 26.0.0 to 27.0.1
- Update **Dockerfile** tooling: uv from 0.12.1 to 0.13.17 and Dart Sass from 1.102.0 to 1.109.0
- Update **GitHub Actions**: actions/checkout from v5 to v7 and astral-sh/setup-uv from v7 to v10.4.2
- Update **Docker publish workflow** actions to pinned latest versions: docker/login-action v4.8.0, docker/metadata-action v6.2.0 and docker/build-push-action v7.4.0

### 🗑 Removed

- Remove unused **django-mptt** and **django-colorfield**, and with them **Pillow**. Old categories migrations now use plain Django fields and produce identical SQL
- Remove **Stripe** and the paid SaaS mode: the `stripe` dependency, the Stripe API routes, the saas models, admin and serializers, and the `SAAS`, `TRIAL_PERIOD` and `STRIPE_*` settings with their startup checks
- Remove the **`/paid/` page**
- Remove the **`IsPaid` write gating**, so writes no longer depend on a subscription
- Migration `saas.0020` drops the `saas_price` and `saas_stripesubscription` tables, and migration `profile.0017` removes `Profile.valid_until` and `Profile.stripe_customer_id`. This data removal is **irreversible**, so back up the database before upgrading if you need it
- Keep `/api/init` keys `saas` and `subscription`, now always `false`, and the user details key `valid_until`, now always `9999-12-31T23:59:59Z`, so older installed apps keep working without an `api_version` change

### 🐛 Bug Fixes

- Restore the missing **saas migration** `0019_alter_stripesubscription_cancel_at_and_more` so `makemigrations --check` is clean

### 🔒 Security

- Fix known vulnerabilities in **dependencies**: Pillow from 10.4.0 to 13.0.0, urllib3 from 1.26.15 to 2.8.1, sqlparse from 0.5.5 to 0.6.1, certifi from 2026.7.22 to 2026.11.20, Jinja2 from 3.1.2 to 3.1.6, idna from 3.4 to 3.22, plus the Django and djangorestframework updates listed above. Pillow was later removed entirely, see Removed
- Update development dependency **pylint** from 4.0.6 to 4.2.0

<!---
## [Unreleased] - yyyy-mm-dd
    10|
### ✨ Feature – for new features
### 🛠 Improvements – for general improvements
### 🚨 Changed – for changes in existing functionality
### ⚠️ Deprecated – for soon-to-be removed features
### 📚 Documentation – for documentation update
### 🗑 Removed – for removed features
### 🐛 Bug Fixes – for any bug fixes
### 🔒 Security – in case of vulnerabilities
### 🏗 Chore – for tidying code

See for sample https://raw.githubusercontent.com/favoloso/conventional-changelog-emoji/master/CHANGELOG.md
-->

## [1.6.0] - 2026-08-02

### 🔒 Security

- Update **dependencies** including Django 6 (#105)
- Update **Dockerfile** to use latest version (#106)

## [1.5.1] - 2024-02-04

### 🐛 Bug Fixes

- Check **email syntax** on update request (#17)

## [1.5.0] - 2024-01-02

### ✨ Feature

- Make **trial period** customizable (#98)
- Set **auto_Sync to True** by default (#99)
- Make product **price as Float** (#100)
- Implement **subscription** model from stripe for Saas application (#101)

### 🔒 Security

- Migrate to **Django 4.2+** (#71)

## [1.4.0] - 2023-06-19

### 🛠 Improvements

- Add boolean to **store if private key has been saved** and verified (#91)

## [1.3.1] - 2023-05-10

### 🔒 Security

- **Bump django** from _4.1.8_ to _4.1.9_ (#85)

### 🐛 Bug Fixes

- **Fix crash** settings if debug false (#86)

## [1.3.0] - 2023-05-09

### 🛠 Improvements

- Apply **auto_sync settings for all accounts** instead of individual one (#81)
- **Log config** for easier deployment (#83)

### 🐛 Bug Fixes

- Settings **autosync** fails (#80)
- **Registration** returing 204 instead of 201 (#82)

## [1.2.0] - 2023-04-24

### ✨ Feature

- Publish **docker** image ([#69](https://github.com/sebastienbarbier/seven23_server/issues/69))
- Improve **self-hosted experience** ([#66](https://github.com/sebastienbarbier/seven23_server/issues/66))

### 📚 Documentation

- Fix broken links to **swagger** and **redoc** ([#68](https://github.com/sebastienbarbier/seven23_server/issues/68))

### 🔒 Security

- Security updates ([#67](https://github.com/sebastienbarbier/seven23_server/issues/67))

## [1.1.0] - 2022-12-13

### ✨ Feature

- Allow **SQLite** for data storage ([#49](https://github.com/sebastienbarbier/seven23_server/issues/49))

### 🔒 Security

- Update dependencies ([#52](https://github.com/sebastienbarbier/seven23_server/issues/52))

### 🐛 Bug Fixes

- Fix broken password/reset/confirm API ([#60](https://github.com/sebastienbarbier/seven23_server/issues/60))

### 🏗 Chore

- Migrate **Continous Integration** from travis-ci to **Github actions** ([#40](https://github.com/sebastienbarbier/seven23_server/issues/40))
- Run within **Docker** ([#48](https://github.com/sebastienbarbier/seven23_server/issues/48))

## [1.0.1] - 2022-04-07

### 🔒 Security

- **Django** Security update ([#46](https://github.com/sebastienbarbier/seven23_server/issues/46))

## [1.0.0] - 2022-06-08

### ✨ Feature

- Initial **data model**
- **REST API** to fetch data models
- **Admin interface** for data handling.
- **Home page** with logo and redirection to [app.seven23.io](https://app.seven23.io)

### 📚 Documentation

- Implement **Swagger** and **redoc**.
- Export `docs` folder on **readthedocs**.
