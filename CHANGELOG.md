# Change Log

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](http://keepachangelog.com/)
and this project adheres to [Semantic Versioning](http://semver.org/).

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
