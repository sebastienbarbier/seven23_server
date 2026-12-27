"""Recent interactive sign-in required before an irreversible action.

Shellui Identity copies ``auth_time`` from the last interactive sign-in into
access tokens. Refreshing a session mints a new token and leaves ``auth_time``
where it was, so a stolen refresh token cannot satisfy this check. The window
matches Identity's own account-deletion limit (five minutes).
"""

import time

from django.conf import settings
from rest_framework.exceptions import PermissionDenied


def claims_dict(auth):
    """Return token claims when ``auth`` is a claim mapping."""
    if isinstance(auth, dict):
        return auth
    return {}


def token_is_stepped_up(claims, now=None):
    """True when ``auth_time`` is a recent unix timestamp."""
    if not isinstance(claims, dict):
        return False
    auth_time = claims.get('auth_time')
    if isinstance(auth_time, bool) or not isinstance(auth_time, (int, float)):
        return False
    current = time.time() if now is None else now
    max_age = settings.SHELLUI_STEP_UP_MAX_AGE
    skew = settings.SHELLUI_CLOCK_SKEW_SECONDS
    if auth_time > current + skew:
        return False
    return (current - auth_time) <= max_age


def require_step_up(request):
    """Raise ``PermissionDenied`` unless the access token was just signed in."""
    if token_is_stepped_up(claims_dict(getattr(request, 'auth', None))):
        return
    raise PermissionDenied('A recent sign-in is required for this action.')
