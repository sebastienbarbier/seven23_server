"""Serializers for wrapped vault key slots.

A plaintext ``cipher`` is refused. The server stores the wrapped key only,
and only inside the length caps on ``VaultKeySlot``.
"""

import json

from rest_framework import serializers

from seven23.models.vault.models import VaultKeySlot


_MAX_KDF_DEPTH = 4
_MAX_KDF_KEYS = 32
_MAX_KDF_STRING = 256


def _kdf_is_small(value, depth):
    """True when ``value`` is a shallow object of short scalars."""
    if depth > _MAX_KDF_DEPTH:
        return False
    if isinstance(value, dict):
        if len(value) > _MAX_KDF_KEYS:
            return False
        return all(
            isinstance(key, str) and len(key) <= _MAX_KDF_STRING and _kdf_is_small(item, depth + 1)
            for key, item in value.items()
        )
    if isinstance(value, list):
        if len(value) > _MAX_KDF_KEYS:
            return False
        return all(_kdf_is_small(item, depth + 1) for item in value)
    if isinstance(value, str):
        return len(value) <= _MAX_KDF_STRING
    if isinstance(value, bool) or value is None:
        return True
    if isinstance(value, int) and not isinstance(value, bool):
        return True
    if isinstance(value, float):
        return True
    return False


class VaultKeySlotSerializer(serializers.ModelSerializer):
    """Create and read a wrapped key slot. ``id`` and ``created_at`` are server-owned."""

    kind = serializers.ChoiceField(choices=[choice[0] for choice in VaultKeySlot.KIND_CHOICES])
    label = serializers.CharField(allow_blank=False, max_length=255)
    credential_id = serializers.CharField(
        allow_blank=True,
        allow_null=True,
        required=False,
        max_length=VaultKeySlot.MAX_CREDENTIAL_ID_LENGTH,
    )
    salt = serializers.CharField(allow_blank=False, max_length=VaultKeySlot.MAX_SALT_LENGTH)
    iv = serializers.CharField(allow_blank=False, max_length=VaultKeySlot.MAX_IV_LENGTH)
    wrapped_key = serializers.CharField(
        allow_blank=False,
        max_length=VaultKeySlot.MAX_WRAPPED_KEY_LENGTH,
    )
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
            if not _kdf_is_small(kdf_params, 1):
                raise serializers.ValidationError({
                    'kdf_params': 'KDF parameters are too large.',
                })
            encoded = json.dumps(kdf_params, separators=(',', ':'))
            if len(encoded.encode('utf-8')) > VaultKeySlot.MAX_KDF_PARAMS_BYTES:
                raise serializers.ValidationError({
                    'kdf_params': 'KDF parameters are too large.',
                })
        credential_id = attrs.get('credential_id', None)
        if credential_id == '':
            attrs['credential_id'] = None
        return attrs
