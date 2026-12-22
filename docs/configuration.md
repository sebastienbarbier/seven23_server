# Configuration

The configuration is done through environment variables within the `seven23/settings.py` file. This allows to have a single source of truth for the configuration, and to easily change it depending on the environment.

Variables can be define in a `.env` file.

## Secret Key

Used to define the secret key used to sign the session cookie.

```shell
SECRET_KEY=<cat walk>
```

## Database url

Used to define access to the database.

```shell
DATABASE_URL=postgresql://username:password@url:port/db
```

## Debug mode

Toggle debug mode.

```shell
DEBUG=1
```

## Allow account creation

Reported by `GET /api/init` for older clients. It does not open a local registration route. People sign in with Shellui Identity, and the first accepted access token creates or links the local user.

```shell
ALLOW_ACCOUNT_CREATION=true # or False
```

## Shellui Identity

Seven23 checks `Authorization: Bearer <access token>` against a Shellui Identity server. The hosted EU defaults below are used when the variables are unset. Set them for a self-hosted Identity server. See [Deployment](deployment.md) for a Compose stack that runs Identity next to Seven23.

```shell
SHELLUI_ISSUER=https://id.eu.shellui.com
SHELLUI_AUDIENCE=shellui
SHELLUI_COMPANY_ID=8
SHELLUI_JWKS_URL=https://id.eu.shellui.com/.well-known/jwks.json
SHELLUI_ADMIN_URL=https://admin.shellui.com
```

| Variable | Default | Role |
| --- | --- | --- |
| `SHELLUI_ISSUER` | `https://id.eu.shellui.com` | Expected `iss` claim, and `shellui.identity_url` on `GET /api/init` |
| `SHELLUI_AUDIENCE` | `shellui` | Expected `aud` claim |
| `SHELLUI_COMPANY_ID` | `8` | The access token `company_id` must match (integer or numeric string). A missing or blank value is `8`. `none` disables the check for a single-tenant private issuer, and `GET /api/init` then returns `company_id: null`. `none` refuses to start when the issuer host is a public `*.shellui.com` host |
| `SHELLUI_JWKS_URL` | `<SHELLUI_ISSUER>/.well-known/jwks.json` | Where Seven23 downloads signing keys. Point this at an internal hostname when the public issuer is not reachable from the Seven23 container |
| `SHELLUI_ADMIN_URL` | `https://admin.shellui.com` | `shellui.admin_url` on `GET /api/init`. Self-hosted stacks usually set this to the Identity admin, for example `http://localhost:8010/admin/` |

Access tokens must be RS256 and include `iss`, `aud`, `exp`, `iat`, `jti`, `sub`, and `token_type` with the value `access`. `exp - iat` must be at most 15 minutes (`SHELLUI_MAX_ACCESS_TOKEN_LIFETIME`, default `900`). Keys are cached for 15 minutes. A `kid` that is not in a fresh cache is rejected without another download. Set `SHELLUI_JWKS_URL` to an internal hostname when the public issuer is not reachable from the Seven23 container. The download does not follow redirects.

`SHELLUI_STEP_UP_MAX_AGE` (default `300`) is how recent `auth_time` must be before account deletion or deletion of a vault recovery factor. `SHELLUI_AUTH_FAILURE_LIMIT` (default `60`) and `SHELLUI_AUTH_FAILURE_WINDOW` (default `60` seconds) rate-limit failed bearer tokens per direct client IP, per process. Past the limit, a bad token gets 429 instead of 401. Valid tokens are always accepted, because clients behind a reverse proxy share one direct IP. Expired tokens are not counted.

`DATA_UPLOAD_MAX_MEMORY_SIZE` (default `33554432`, 32 MB) caps a request body. Bulk imports and the vault migration send all rows in one body.

## Hosts and browser origins

```shell
ALLOWED_HOSTS=localhost,127.0.0.1
CSRF_TRUSTED_ORIGINS=http://localhost:3000,http://localhost:8000
CORS_ALLOWED_ORIGINS=http://localhost:3000
```

| Variable | When unset | When set |
| --- | --- | --- |
| `ALLOWED_HOSTS` | No host is accepted (set this before serving traffic). With `DEBUG=true`, `runserver` still allows localhost | Comma-separated hostnames, no scheme |
| `CSRF_TRUSTED_ORIGINS` | `https://seven23.io` and `https://*.seven23.io` | Replaces that list. Full origins, including the scheme |
| `CORS_ALLOWED_ORIGINS` | No browser origin is allowed | Only those origins. `http://localhost:3000` is the local frontend |

`SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE` default to true when `DEBUG` is false. `SECURE_HSTS_SECONDS` defaults to one year when `DEBUG` is false, and to `0` when `DEBUG` is true. `SECURE_SSL_REDIRECT` defaults to false. Set it to true behind HTTPS. `/api/health` is exempt so the container probe can stay on HTTP. For a local HTTP trial set the cookie flags and `SECURE_HSTS_SECONDS` to false and `0`.

When `DEBUG` is false and `EMAIL_HOST` is empty, mail is discarded and is not printed to the logs. Set `EMAIL_HOST` so new-user notices are delivered. With `DEBUG` true and no `EMAIL_HOST`, mail is printed to the console.

Dev Compose sets the local frontend origins for you. Production Compose reads `SEVEN23_ALLOWED_HOSTS`, `SEVEN23_CSRF_TRUSTED_ORIGINS`, and `SEVEN23_CORS_ALLOWED_ORIGINS` from `.env`.
