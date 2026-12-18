"""Zero-knowledge vault key slot API.

Callers read and write only their own slots. Deleting the last remaining
slot is rejected so a vault cannot be left with no way to unwrap it.
"""

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from seven23.api.vault.serializers import VaultKeySlotSerializer
from seven23.models.vault.models import VaultKeySlot

VAULT_VERSION = 1


def _slots_for(user):
    return VaultKeySlot.objects.filter(user=user)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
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
def vault_slot_create(request):
    """Store one wrapped key slot for the signed-in user."""
    if not isinstance(request.data, dict):
        return Response(
            {'detail': 'Expected a JSON object.'},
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
def vault_slot_delete(request, slot_id):
    """Delete one of the signed-in user's key slots.

    Another user's slot id answers 404. The last remaining slot answers 400.
    """
    try:
        slot = _slots_for(request.user).get(pk=slot_id)
    except VaultKeySlot.DoesNotExist:
        return Response(status=status.HTTP_404_NOT_FOUND)
    if _slots_for(request.user).count() <= 1:
        return Response(
            {'detail': 'Cannot delete the last key slot.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    slot.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)
