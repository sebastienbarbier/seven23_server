"""API maintenance gate and last-seen tracking.

Both use Shellui Bearer authentication. A missing or invalid token is treated
as anonymous: maintenance mode answers 503, and last-seen is left unchanged.
DRF still returns 401 when a view requires a valid token.
"""

from django.http import HttpResponse
from django.utils import timezone

from seven23 import settings
from seven23.auth.authentication import optional_user
from seven23.models.profile.models import Profile


def maintenance_middleware(get_response):
    """During maintenance, only Django superusers may call ``/api``."""

    def middleware(request):
        if settings.MAINTENANCE and request.path.startswith('/api'):
            user = optional_user(request)
            if user is None or not user.is_superuser:
                return HttpResponse(status=503)

        response = get_response(request)
        return response

    return middleware


def active_user_middleware(get_response):
    """Record the day of the latest authenticated API call on the profile."""

    def middleware(request):
        user = optional_user(request)
        if user is not None and user.is_authenticated and not user.is_superuser:
            if not hasattr(user, 'profile'):
                Profile.objects.create(user=user)

            now = timezone.now()
            last_api_call = user.profile.last_api_call
            day_changed = (
                now.year != last_api_call.year
                or now.month != last_api_call.month
                or now.day != last_api_call.day
            )
            if day_changed:
                user.profile.last_api_call = now
                user.save()

        response = get_response(request)
        return response

    return middleware
