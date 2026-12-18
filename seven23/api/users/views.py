"""Signed-in user profile and account deletion."""

from django.http import HttpResponse
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from seven23.api.throttles import AccountDeleteThrottle
from seven23.api.users.serializers import UserProfileSerializer
from seven23.auth.step_up import require_step_up
from seven23.models.profile.models import Profile


def _ensure_profile(user):
    if not hasattr(user, 'profile'):
        Profile.objects.create(user=user)


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
@throttle_classes([AccountDeleteThrottle])
def user_profile(request):
    """Read or update the Seven23 profile, or delete the local account."""
    if request.method == 'DELETE':
        return _delete_user(request)
    _ensure_profile(request.user)
    if request.method == 'PATCH':
        serializer = UserProfileSerializer(
            request.user,
            data=request.data,
            partial=True,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
    serializer = UserProfileSerializer(request.user, context={'request': request})
    return Response(serializer.data)


def _delete_user(request):
    """Delete the signed-in user and cascaded Seven23 data.

    A bearer token is not enough. Identity must have put a recent ``auth_time``
    on the access token (a fresh interactive sign-in, not a refresh).
    """
    require_step_up(request)
    request.user.delete()
    return HttpResponse(status=200)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
@throttle_classes([AccountDeleteThrottle])
def delete_user(request):
    """``DELETE /api/v1/user/delete``. Same behaviour as ``DELETE /api/v1/user/``."""
    return _delete_user(request)
