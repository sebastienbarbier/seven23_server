"""Zero-knowledge vault key slot API.

Callers read and write only their own slots. Deleting the last remaining
slot is rejected so a vault cannot be left with no way to unwrap it. The
delete of a recovery key, or of the slot that would leave only one, requires
a recent Identity sign-in. Creates and deletes run in a transaction so two
parallel deletes cannot both pass the last-slot check.
"""

from django.contrib.auth import get_user_model
from django.db import connection, transaction
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from seven23.api.throttles import VaultWriteThrottle
from seven23.api.vault.serializers import VaultKeySlotSerializer
from seven23.auth.step_up import require_step_up
from seven23.models.vault.models import VaultKeySlot

VAULT_VERSION = 1


def _slots_for(user):
    return VaultKeySlot.objects.filter(user=user)


def _lock_slots(user):
    queryset = _slots_for(user).order_by('id')
    if connection.features.has_select_for_update:
        queryset = queryset.select_for_update()
    return list(queryset)


def _lock_user(user):
    queryset = get_user_model().objects.filter(pk=user.pk)
    if connection.features.has_select_for_update:
        queryset = queryset.select_for_update()
    queryset.get()


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@throttle_classes([VaultWriteThrottle])
def vault_detail(request):
    """Return whether this user has a vault and the wrapped key slots."""
    slots = _slots_for(request.user)
    return Response({
        'has_vault': slots.exists(),
        'version': VAULT_VERSION,
        'key_slots': VaultKeySlotSerializer(slots, many=True).data,
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([VaultWriteThrottle])
def vault_slot_create(request):
    """Store one wrapped key slot for the signed-in user."""
    if not isinstance(request.data, dict):
        return Response(
            {'detail': 'Expected a JSON object.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    with transaction.atomic():
        _lock_user(request.user)
        if _slots_for(request.user).count() >= VaultKeySlot.MAX_SLOTS_PER_USER:
            return Response(
                {'detail': 'Too many key slots.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = VaultKeySlotSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        slot = serializer.save(user=request.user)
    return Response(
        VaultKeySlotSerializer(slot).data,
        status=status.HTTP_201_CREATED,
    )


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
@throttle_classes([VaultWriteThrottle])
def vault_slot_delete(request, slot_id):
    """Delete one of the signed-in user's key slots.

    Another user's slot id answers 404. The last remaining slot answers 400.
    Deleting a recovery key, or the slot that would leave only one, requires
    a recent sign-in (``auth_time``).
    """
    with transaction.atomic():
        locked = _lock_slots(request.user)
        slot = next((item for item in locked if item.id == slot_id), None)
        if slot is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if len(locked) <= 1:
            return Response(
                {'detail': 'Cannot delete the last key slot.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        recovery = slot.kind == VaultKeySlot.KIND_RECOVERY_KEY
        if recovery or len(locked) == 2:
            require_step_up(request)
        slot.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)
