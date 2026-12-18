"""Serializer for a user's own profile row.

``key_verified`` is writable. When a request is in the serializer context,
the instance must belong to ``request.user``.
"""
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from seven23.models.profile.models import Profile

class ProfileSerializer(serializers.HyperlinkedModelSerializer):
    class Meta:
        model = Profile
        fields = ['avatar', 'auto_sync', 'key_verified', 'social_networks']

    def update(self, instance, validated_data):
        request = self.context.get('request')
        if request is not None and instance.user_id != getattr(request.user, 'pk', None):
            raise PermissionDenied('You can only update your own profile.')
        return super().update(instance, validated_data)
