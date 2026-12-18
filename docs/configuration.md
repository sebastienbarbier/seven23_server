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
| `SHELLUI_COMPANY_ID` | `8` | When set, the access token `company_id` must match (integer or numeric string). An empty value disables the check for a single-tenant Identity server, and `GET /api/init` then returns `company_id: null` |
| `SHELLUI_JWKS_URL` | `<SHELLUI_ISSUER>/.well-known/jwks.json` | Where Seven23 downloads signing keys. Point this at an internal hostname when the public issuer is not reachable from the Seven23 container |
| `SHELLUI_ADMIN_URL` | `https://admin.shellui.com` | `shellui.admin_url` on `GET /api/init`. Self-hosted stacks usually set this to the Identity admin, for example `http://localhost:8010/admin/` |

Access tokens must be RS256 and include `iss`, `aud`, `exp`, `iat`, `jti`, `sub`, and `token_type` with the value `access`. Keys are cached and fetched again when a token names a `kid` that is not in the cache.

## Hosts and browser origins

```shell
ALLOWED_HOSTS=localhost,127.0.0.1
CSRF_TRUSTED_ORIGINS=http://localhost:3000,http://localhost:8000
CORS_ALLOWED_ORIGINS=http://localhost:3000
```

| Variable | When unset | When set |
| --- | --- | --- |
| `ALLOWED_HOSTS` | `*` (any host) | Comma-separated hostnames, no scheme |
| `CSRF_TRUSTED_ORIGINS` | `https://seven23.io` and `https://*.seven23.io` | Replaces that list. Full origins, including the scheme |
| `CORS_ALLOWED_ORIGINS` | Every browser origin is allowed | Only those origins. `http://localhost:3000` is the local frontend |

Dev Compose sets the local frontend origins for you. Production Compose reads `SEVEN23_ALLOWED_HOSTS`, `SEVEN23_CSRF_TRUSTED_ORIGINS`, and `SEVEN23_CORS_ALLOWED_ORIGINS` from `.env`.
