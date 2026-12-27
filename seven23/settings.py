"""
Django settings for seven23 project.

For more information on this file, see
https://docs.djangoproject.com/en/1.6/topics/settings/

For the full list of settings and their values, see
https://docs.djangoproject.com/en/1.6/ref/settings/
"""

# Build paths inside the project like this: os.path.join(BASE_DIR, ...)
import os
import tomllib
import dj_database_url

from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key

from seven23.logs import print_settings_report
from seven23.sentry_scrub import SENTRY_DATA_COLLECTION, sentry_before_send
from seven23.shellui_config import CompanyFilterError, resolve_company_filter

# Errors is an array of variable name as string
# to display report at the end of settings
errors = []

if os.environ.get('SENTRY_DSN'):
    import sentry_sdk
    from sentry_sdk.integrations.django import DjangoIntegration

    sentry_sdk.init(
        dsn=os.environ.get('SENTRY_DSN'),
        environment=os.getenv('SENTRY_ENVIRONMENT', 'undefined'),
        integrations=[DjangoIntegration()],
        data_collection=SENTRY_DATA_COLLECTION,
        before_send=sentry_before_send,
    )

BASE_DIR = os.path.dirname(os.path.dirname(__file__))

with open(os.path.join(BASE_DIR, 'pyproject.toml'), 'rb') as pyproject:
    VERSION = tomllib.load(pyproject)['project']['version']

API_VERSION = [2, 0, 0]

# Shellui Identity. Hosted EU is the default. Self-hosted servers override these.
# A missing or blank SHELLUI_COMPANY_ID stays on company 8. Set the value to
# "none" to disable the filter for a single-tenant private issuer. A public
# Shellui issuer (*.shellui.com) refuses to start with the filter disabled.
SHELLUI_ISSUER = os.environ.get('SHELLUI_ISSUER', 'https://id.eu.shellui.com')
SHELLUI_AUDIENCE = os.environ.get('SHELLUI_AUDIENCE', 'shellui')
SHELLUI_JWKS_URL = os.environ.get('SHELLUI_JWKS_URL') or (
    SHELLUI_ISSUER.rstrip('/') + '/.well-known/jwks.json'
)
SHELLUI_ADMIN_URL = os.environ.get('SHELLUI_ADMIN_URL') or 'https://admin.shellui.com'
try:
    SHELLUI_COMPANY_ID = resolve_company_filter(
        'SHELLUI_COMPANY_ID' in os.environ,
        os.environ.get('SHELLUI_COMPANY_ID'),
        SHELLUI_ISSUER,
    )
except CompanyFilterError as exc:
    raise ImproperlyConfigured(str(exc)) from exc

# Identity access tokens default to 5 minutes. App tokens are capped at 15.
# Anything longer is rejected. Destructive routes also require auth_time
# inside SHELLUI_STEP_UP_MAX_AGE (Identity's own account-deletion window).
SHELLUI_MAX_ACCESS_TOKEN_LIFETIME = int(os.environ.get('SHELLUI_MAX_ACCESS_TOKEN_LIFETIME', '900'))
SHELLUI_STEP_UP_MAX_AGE = int(os.environ.get('SHELLUI_STEP_UP_MAX_AGE', '300'))
SHELLUI_CLOCK_SKEW_SECONDS = int(os.environ.get('SHELLUI_CLOCK_SKEW_SECONDS', '30'))
SHELLUI_AUTH_FAILURE_LIMIT = int(os.environ.get('SHELLUI_AUTH_FAILURE_LIMIT', '60'))
SHELLUI_AUTH_FAILURE_WINDOW = int(os.environ.get('SHELLUI_AUTH_FAILURE_WINDOW', '60'))

# Django refuses bodies over 2.5 MB by default. A bulk import, or the vault
# migration of a few thousand transactions, is one JSON body larger than that.
DATA_UPLOAD_MAX_MEMORY_SIZE = int(os.environ.get('DATA_UPLOAD_MAX_MEMORY_SIZE', str(32 * 1024 * 1024)))

PROJECT_PATH = os.path.realpath(os.path.dirname(__file__))

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.environ.get('SECRET_KEY')
# If secret Key is empty we generate one
if not SECRET_KEY:
    SECRET_KEY = get_random_secret_key()
    errors.append("SECRET_KEY")

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get('DEBUG', 'false').lower() in ('true', '1')
MAINTENANCE = os.environ.get('MAINTENANCE', 'false').lower() in ('true', '1')


def _env_bool(name, default):
    """Read a boolean environment variable, or return ``default`` when unset."""
    raw = os.environ.get(name)
    if raw is None or raw.strip() == '':
        return default
    return raw.lower() in ('true', '1', 'yes')


# Cookies and HSTS follow DEBUG unless the environment sets them. SSL redirect
# stays off unless requested: a health check on plain HTTP inside the container
# would otherwise follow a redirect to a TLS port that is not listening.
# /api/health is exempt so the container probe still works when redirect is on.
SESSION_COOKIE_SECURE = _env_bool('SESSION_COOKIE_SECURE', not DEBUG)
CSRF_COOKIE_SECURE = _env_bool('CSRF_COOKIE_SECURE', not DEBUG)
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
SECURE_SSL_REDIRECT = _env_bool('SECURE_SSL_REDIRECT', False)
SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', '0' if DEBUG else '31536000'))
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_REDIRECT_EXEMPT = [r'^api/health$']

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Kept on /api/init for older clients. Sign-in is Shellui Identity, so this
# flag no longer opens a local registration route.
ALLOW_ACCOUNT_CREATION = \
    os.environ.get('ALLOW_ACCOUNT_CREATION', 'false').lower() == 'true' or\
    os.environ.get('ALLOW_ACCOUNT_CREATION', '0') == '1'

APPEND_SLASH = True


def _csv_env(name):
    """Split a comma-separated environment variable into a list of values."""
    return [part.strip() for part in os.environ.get(name, '').split(',') if part.strip()]

# Unset refuses every host. Set ALLOWED_HOSTS before serving traffic.
# Django's runserver still allows localhost while DEBUG is true.
_allowed_hosts = _csv_env('ALLOWED_HOSTS')
ALLOWED_HOSTS = _allowed_hosts

DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'

# Absolute filesystem path to the directory that will hold user-uploaded files.
# Example: '/home/media/media.lawrence.com/media/'
MEDIA_ROOT = BASE_DIR + '/media/'

# URL that handles the media served from MEDIA_ROOT. Make sure to use a
# trailing slash.
# Examples: 'http://media.lawrence.com/media/', 'http://example.com/media/'
MEDIA_URL = '/_media/'
# Absolute path to the directory static files should be collected to.
# Don't put anything in this directory yourself; store your static files
# in apps' 'static/' subdirectories and in STATICFILES_DIRS.
# Example: '/home/media/media.lawrence.com/static/'

# Static files (CSS, JavaScript, Images)

MIDDLEWARE = ()

STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'collectstatic')

if os.environ.get('STORAGE', 'false').lower() == 's3':
    # aws settings
    AWS_S3_ENDPOINT_URL = os.getenv('AWS_S3_ENDPOINT_URL', "https://cellar-c2.services.clever-cloud.com")
    S3_USE_SIGV4 = False
    AWS_S3_SIGNATURE_VERSION = "s3"
    AWS_ACCESS_KEY_ID = os.getenv('AWS_ACCESS_KEY_ID')
    AWS_SECRET_ACCESS_KEY = os.getenv('AWS_SECRET_ACCESS_KEY')
    AWS_STORAGE_BUCKET_NAME = os.getenv('AWS_STORAGE_BUCKET_NAME')
    AWS_DEFAULT_ACL = 'public-read'
    AWS_S3_CUSTOM_DOMAIN = os.getenv('AWS_S3_CUSTOM_DOMAIN')
    AWS_S3_OBJECT_PARAMETERS = {'CacheControl': 'max-age=0'}
    AWS_S3_FILE_OVERWRITE = True
    # s3 static settings
    AWS_LOCATION = 'static'
    STATIC_URL = f'https://{AWS_S3_CUSTOM_DOMAIN}/{AWS_LOCATION}/'
    STORAGES = {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
        },
        "staticfiles": {
            "BACKEND": "storages.backends.s3boto3.S3Boto3Storage",
        },
    }
    STATIC_ROOT = os.path.join(BASE_DIR, 'collectstatic')
elif not DEBUG or os.environ.get('STORAGE', '').lower() == 'whitenoise':
    STORAGES = {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
        },
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
        },
    }
    MIDDLEWARE = MIDDLEWARE + ('whitenoise.middleware.WhiteNoiseMiddleware',)

STATICFILES_DIRS = (
  os.path.join(BASE_DIR, 'seven23/static'),
)

LOGIN_URL = '/'

# Database confugration using environment variable DATABASES_URL
DATABASE_URL = os.environ.get('DATABASE_URL')
DATABASES = {}
if DATABASE_URL:
    DATABASES['default'] = dj_database_url.parse(DATABASE_URL, conn_max_age=600)
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': 'db.sqlite3'
        }
    }

STATICFILES_FINDERS = [
    'django.contrib.staticfiles.finders.FileSystemFinder',
    'django.contrib.staticfiles.finders.AppDirectoriesFinder',
    'sass_processor.finders.CssFinder',
]

# Dart Sass supports expanded|compressed (libsass's "nested" is not valid).
SASS_OUTPUT_STYLE = 'compressed'


TEMPLATES = [
    {
        'BACKEND':
            'django.template.backends.django.DjangoTemplates'
        ,
        'DIRS': [
            BASE_DIR + '/seven23/templates'
        ],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages'
            ]
        }
    },
]

# Application definition
INSTALLED_APPS = (
    'sass_processor',
    'compressor',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'drf_spectacular',
    'storages',
    'seven23.models.accounts',
    'seven23.models.categories',
    'seven23.models.currency',
    'seven23.models.identity',
    'seven23.models.profile',
    'seven23.models.saas',
    'seven23.models.terms',
    'seven23.models.tokens',
    'seven23.models.transactions',
    'seven23.models.vault',
)

MIDDLEWARE = (
    'django.middleware.security.SecurityMiddleware',
) + MIDDLEWARE + (
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'seven23.middleware.maintenance_middleware',
    'seven23.middleware.active_user_middleware',
)

# Unset keeps the public seven23.io origins. Set CSRF_TRUSTED_ORIGINS to replace them.
_csrf_origins = _csv_env('CSRF_TRUSTED_ORIGINS')
CSRF_TRUSTED_ORIGINS = _csrf_origins or [
    'https://seven23.io',
    'https://*.seven23.io',
]

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'seven23.auth.authentication.ShelluiAuthentication',
    ),
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        # Ordinary sync stays generous. Destructive routes use tighter scopes.
        'anon': '600/minute',
        'user': '2000/minute',
        'vault_write': '30/minute',
        'account_delete': '5/hour',
    },
    'DEFAULT_FILTER_BACKENDS': ('django_filters.rest_framework.DjangoFilterBackend',),
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
}

SPECTACULAR_SETTINGS = {
    'TITLE': 'Seven23 API',
    'DESCRIPTION': (
        '<strong>To use authentication</strong>, click on the authorize button and paste a '
        'Shellui Identity access token. Send it as '
        '<code>Authorization: Bearer &lt;token&gt;</code>. '
        'The token is an RS256 JWT from the issuer advertised by <code>/api/init</code>.'
    ),
    'VERSION': 'v2',
    'CONTACT': {'email': 'seven23@sebastienbarbier.com'},
    'LICENSE': {'name': 'MIT License'},
    'SERVE_INCLUDE_SCHEMA': False,
    'PREPROCESSING_HOOKS': [
        'seven23.schema.clean_caret_router_paths',
    ],
    'SECURITY': [{'BearerAuth': []}],
    'APPEND_COMPONENTS': {
        'securitySchemes': {
            'BearerAuth': {
                'type': 'http',
                'scheme': 'bearer',
                'bearerFormat': 'JWT',
                'description': (
                    'Shellui Identity access token. '
                    'Example: "Bearer eyJhbGciOiJSUzI1NiIs..."'
                ),
            }
        }
    },
}

LOGIN_URL = '/admin/'

ROOT_URLCONF = 'seven23.urls'

WSGI_APPLICATION = 'seven23.wsgi.application'

# Unset allows no browser origin. CORS_ALLOWED_ORIGINS is a comma-separated list.
_cors_origins = _csv_env('CORS_ALLOWED_ORIGINS')
CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOWED_ORIGINS = _cors_origins

CONTACT_EMAIL = os.environ.get('CONTACT_EMAIL')
DEFAULT_FROM_EMAIL = CONTACT_EMAIL

EMAIL_HOST = os.environ.get('EMAIL_HOST')
EMAIL_PORT = os.environ.get('EMAIL_PORT')
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD')
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS')

# Console mail writes the new-user message (username and email) into container
# logs. That is acceptable only while DEBUG is on. Production without SMTP
# discards the message instead of logging it. Set EMAIL_HOST to deliver it.
if EMAIL_HOST:
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
elif DEBUG:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
    errors.append('EMAIL_BACKEND')
else:
    EMAIL_BACKEND = 'django.core.mail.backends.dummy.EmailBackend'
    errors.append('EMAIL_DISCARD')

# Internationalization
# https://docs.djangoproject.com/en/1.6/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True
