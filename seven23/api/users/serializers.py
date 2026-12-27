"""Serializer for the signed-in Seven23 profile."""

from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from seven23.models.profile.models import Profile
from seven23.models.vault.models import VaultKeySlot


def metadata_flag(request, name):
    """Read a boolean from the access token ``user_metadata`` claim.

    Only a JSON boolean ``true`` counts. These values are display hints from
    Identity. They are not Django's ``User.is_staff`` and they do not grant
    access to any Seven23 route. Identity may let a person edit their own
    metadata, so a client must not treat the flags as an authorization decision.
    """
    auth = request.auth if isinstance(getattr(request, 'auth', None), dict) else {}
    metadata = auth.get('user_metadata')
    if not isinstance(metadata, dict):
        return False
    return metadata.get(name) is True


class UserProfileSerializer(serializers.Serializer):
    """Flat user profile returned by ``/api/v1/user/``.

    ``key_verified`` is the signed-in user's own "recovery key saved" flag.
    ``PATCH`` sets it with a top-level boolean, ``{"key_verified": true}``.
    A nested ``{"profile": {...}}`` body is not part of this contract and is
    ignored. The write always targets ``request.user`` and cannot change
    another account.

    ``shellui_is_staff`` and ``shellui_is_company_owner`` repeat Identity
    ``user_metadata`` under names that are not Django's staff flag.
    """

    id = serializers.IntegerField(read_only=True)
    email = serializers.EmailField(read_only=True)
    first_name = serializers.CharField(allow_blank=True, required=False, max_length=150)
    avatar = serializers.ChoiceField(choices=Profile.AVATAR_OPTIONS, required=False)
    auto_sync = serializers.BooleanField(required=False)
    key_verified = serializers.BooleanField(required=False)
    social_networks = serializers.CharField(
        allow_blank=True,
        required=False,
        max_length=4000,
    )
    shellui_is_company_owner = serializers.BooleanField(read_only=True)
    shellui_is_staff = serializers.BooleanField(read_only=True)
    has_vault = serializers.BooleanField(read_only=True)

    def to_representation(self, instance):
        request = self.context['request']
        profile = instance.profile
        return {
            'id': instance.id,
            'email': instance.email,
            'first_name': instance.first_name,
            'avatar': profile.avatar,
            'auto_sync': profile.auto_sync,
            'key_verified': profile.key_verified,
            'social_networks': profile.social_networks or '',
            'shellui_is_company_owner': metadata_flag(request, 'is_company_owner'),
            'shellui_is_staff': metadata_flag(request, 'is_staff'),
            'has_vault': VaultKeySlot.objects.filter(user=instance).exists(),
        }

    def create(self, validated_data):
        raise NotImplementedError('Users are created from a Shellui access token.')

    def update(self, instance, validated_data):
        request = self.context.get('request')
        if request is None or instance.pk != getattr(request.user, 'pk', None):
            raise PermissionDenied('You can only update your own profile.')
        profile = instance.profile
        if 'first_name' in validated_data:
            instance.first_name = validated_data['first_name']
            instance.save(update_fields=['first_name'])
        profile_fields = []
        for field in ('avatar', 'auto_sync', 'key_verified', 'social_networks'):
            if field in validated_data:
                setattr(profile, field, validated_data[field])
                profile_fields.append(field)
        if profile_fields:
            profile.save(update_fields=profile_fields)
        return instance
