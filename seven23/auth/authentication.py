"""DRF authentication against a Shellui Identity access token.

Verifies ``Authorization: Bearer <jwt>`` with the Identity JWKS (RS256).
Checks ``iss``, ``aud``, ``exp``, ``iat``, ``jti``, ``token_type == "access"``,
a maximum ``exp - iat``, and ``company_id`` when ``SHELLUI_COMPANY_ID`` is set.
The first accepted token for an ``(issuer, sub)`` pair links or creates the
local user. Email adoption requires ``email_verified`` to be true.
"""

import jwt
from django.conf import settings
from django.core.cache import cache
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed, Throttled

from seven23.auth.jwks import JwksError, UnknownSigningKey, get_jwks_cache
from seven23.models.identity.linking import (
    AmbiguousEmailLink,
    LinkConflict,
    UnverifiedEmailLink,
    resolve_user,
)
from seven23.shellui_config import company_ids_match


class UncountedFailure(AuthenticationFailed):
    """A rejected token that is not evidence of guessing.

    Raised for a correctly signed token that expired, which every client sends
    now and then, and when this server cannot load the signing keys.
    """


_REQUIRED_CLAIMS = ['exp', 'iat', 'iss', 'aud', 'jti', 'sub', 'token_type']


def _bearer_token(request):
    header = request.META.get('HTTP_AUTHORIZATION', '')
    if not header:
        return None
    parts = header.split()
    if len(parts) == 1 or parts[0].lower() != 'bearer':
        return None
    if len(parts) != 2 or not parts[1]:
        raise AuthenticationFailed('Invalid bearer token.')
    return parts[1]


def _claim_text(value):
    if isinstance(value, str):
        return value.strip()
    return ''


def _client_ip(request):
    """Direct peer address. Forwarded headers are not trusted here.

    Behind a reverse proxy every client shares this address, so it must never
    decide whether a valid token is accepted.
    """
    return request.META.get('REMOTE_ADDR') or 'unknown'


def _failure_key(request):
    return f'seven23-auth-fail:{_client_ip(request)}'


def auth_failures_blocked(request):
    """True when this IP has too many recent authentication failures."""
    count = cache.get(_failure_key(request), 0)
    return count >= settings.SHELLUI_AUTH_FAILURE_LIMIT


def record_auth_failure(request):
    """Count one failed bearer authentication for this IP."""
    key = _failure_key(request)
    window = settings.SHELLUI_AUTH_FAILURE_WINDOW
    if cache.add(key, 1, timeout=window):
        return
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=window)


def _reject_long_lived_token(claims):
    """Reject an access token whose lifetime is longer than Identity's cap.

    Shellui access tokens default to five minutes. App tokens are capped at
    fifteen. A longer ``exp - iat`` is not an access token this server accepts.
    There is no denylist here: Identity must keep tokens short, and destructive
    routes also require a recent ``auth_time``.
    """
    exp = claims.get('exp')
    iat = claims.get('iat')
    if isinstance(exp, bool) or isinstance(iat, bool):
        raise AuthenticationFailed('Invalid token.')
    if not isinstance(exp, (int, float)) or not isinstance(iat, (int, float)):
        raise AuthenticationFailed('Invalid token.')
    if exp <= iat or (exp - iat) > settings.SHELLUI_MAX_ACCESS_TOKEN_LIFETIME:
        raise AuthenticationFailed('Token lifetime is too long.')


def _jwt_failure(exc):
    if isinstance(exc, jwt.ExpiredSignatureError):
        # PyJWT checks the signature before the dates.
        return UncountedFailure('Token has expired.')
    if isinstance(exc, jwt.InvalidIssuerError):
        return AuthenticationFailed('Invalid issuer.')
    if isinstance(exc, jwt.InvalidAudienceError):
        return AuthenticationFailed('Invalid audience.')
    if isinstance(exc, jwt.ImmatureSignatureError):
        return AuthenticationFailed('Invalid issued-at time.')
    return AuthenticationFailed('Invalid token.')


def _signing_key(token):
    try:
        header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError as exc:
        raise AuthenticationFailed('Invalid token.') from exc
    if header.get('alg') != 'RS256':
        raise AuthenticationFailed('Invalid token.')
    try:
        return get_jwks_cache().get_key(header.get('kid'))
    except UnknownSigningKey as exc:
        raise AuthenticationFailed('Unknown signing key.') from exc
    except JwksError as exc:
        raise UncountedFailure('Unable to load signing keys.') from exc


def _verify_token(token):
    key = _signing_key(token)
    options = {
        'require': _REQUIRED_CLAIMS,
        'verify_signature': True,
        'verify_exp': True,
        'verify_iat': True,
        'verify_aud': True,
        'verify_iss': True,
    }
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=['RS256'],
            audience=settings.SHELLUI_AUDIENCE,
            issuer=settings.SHELLUI_ISSUER,
            options=options,
        )
    except jwt.InvalidTokenError as exc:
        raise _jwt_failure(exc) from exc

    if claims.get('token_type') != 'access':
        raise AuthenticationFailed('Invalid token type.')
    if not _claim_text(claims.get('jti')):
        raise AuthenticationFailed('Invalid token.')
    _reject_long_lived_token(claims)
    if not company_ids_match(settings.SHELLUI_COMPANY_ID, claims.get('company_id')):
        raise AuthenticationFailed('Invalid company.')
    return claims


class ShelluiAuthentication(BaseAuthentication):
    """Authenticate a request with a Shellui Identity access token."""

    www_authenticate_realm = 'api'

    def authenticate(self, request):
        django_request = getattr(request, '_request', request)
        cached = getattr(django_request, 'shellui_auth', None)
        if cached is not None:
            return cached
        # Middleware and the view both authenticate. Keep a failed result so
        # an unknown kid refreshes the JWKS once per request, not twice.
        cached_error = getattr(django_request, 'shellui_auth_error', None)
        if cached_error is not None:
            raise cached_error

        try:
            result = self._authenticate_token(request)
        except AuthenticationFailed as exc:
            error = self._limited(request, exc)
            django_request.shellui_auth_error = error
            if error is exc:
                raise
            raise error from exc
        if result is not None:
            django_request.shellui_auth = result
        return result

    @staticmethod
    def _limited(request, error):
        """Count a failure, and answer 429 once this address has too many.

        The limit only changes the answer to a bad token. A valid token was
        already accepted, so one client cannot lock out the others.
        """
        if isinstance(error, UncountedFailure):
            return error
        if auth_failures_blocked(request):
            return Throttled(detail='Too many authentication attempts.')
        record_auth_failure(request)
        return error

    def _authenticate_token(self, request):
        token = _bearer_token(request)
        if token is None:
            return None

        try:
            claims = _verify_token(token)
            issuer = _claim_text(claims.get('iss')) or settings.SHELLUI_ISSUER
            user = resolve_user(
                issuer,
                claims.get('sub'),
                claims.get('email'),
                email_verified=claims.get('email_verified') is True,
            )
        except AmbiguousEmailLink as exc:
            raise AuthenticationFailed(
                'Multiple unlinked accounts share this email address.'
            ) from exc
        except UnverifiedEmailLink as exc:
            raise UncountedFailure(
                'A Seven23 account already uses this email address, but the address is not '
                'verified. Your data is safe. Sign in with an email link to open it.'
            ) from exc
        except LinkConflict as exc:
            raise AuthenticationFailed('Unable to link this account.') from exc
        except ValueError as exc:
            raise AuthenticationFailed('Invalid token.') from exc

        if not user.is_active:
            raise AuthenticationFailed('User is inactive.')
        return (user, claims)

    def authenticate_header(self, request):
        return f'Bearer realm="{self.www_authenticate_realm}"'


def authenticate_request(request):
    """Return ``(user, claims)`` or None. Invalid tokens raise."""
    return ShelluiAuthentication().authenticate(request)


def optional_user(request):
    """Best-effort user for middleware. Failures behave as anonymous."""
    try:
        authenticated = authenticate_request(request)
    except (AuthenticationFailed, Throttled):
        return None
    if authenticated is None:
        return None
    user, _claims = authenticated
    if not getattr(user, 'is_authenticated', False):
        return None
    return user
