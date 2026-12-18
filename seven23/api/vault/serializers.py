"""Serializers for wrapped vault key slots.

A plaintext ``cipher`` is refused. The server stores the wrapped key only.
"""

from rest_framework import serializers

from seven23.models.vault.models import VaultKeySlot


class VaultKeySlotSerializer(serializers.ModelSerializer):
    """Create and read a wrapped key slot. ``id`` and ``created_at`` are server-owned."""

    kind = serializers.ChoiceField(choices=[choice[0] for choice in VaultKeySlot.KIND_CHOICES])
    label = serializers.CharField(allow_blank=False, max_length=255)
    credential_id = serializers.CharField(allow_blank=True, allow_null=True, required=False)
    salt = serializers.CharField(allow_blank=False)
    iv = serializers.CharField(allow_blank=False)
    wrapped_key = serializers.CharField(allow_blank=False)
    kdf_params = serializers.JSONField(required=False, allow_null=True)

    class Meta:
        model = VaultKeySlot
        fields = (
            'id',
            'kind',
            'label',
            'credential_id',
            'salt',
            'iv',
            'wrapped_key',
            'kdf_params',
            'created_at',
        )
        read_only_fields = ('id', 'created_at')

    def validate(self, attrs):
        initial = getattr(self, 'initial_data', None)
        if isinstance(initial, dict) and 'cipher' in initial:
            raise serializers.ValidationError({
                'cipher': 'Plaintext encryption keys are not accepted.',
            })
        kdf_params = attrs.get('kdf_params', serializers.empty)
        if kdf_params is not serializers.empty and kdf_params is not None:
            if not isinstance(kdf_params, dict):
                raise serializers.ValidationError({
                    'kdf_params': 'Expected a JSON object.',
                })
        credential_id = attrs.get('credential_id', None)
        if credential_id == '':
            attrs['credential_id'] = None
        return attrs
