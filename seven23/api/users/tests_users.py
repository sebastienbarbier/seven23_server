"""Profile read, update and account deletion."""
# pylint: disable=missing-function-docstring

import time

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.request import Request
from rest_framework.test import APIClient, APIRequestFactory, force_authenticate

from seven23.api.users.serializers import UserProfileSerializer
from seven23.models.accounts.models import Account
from seven23.models.profile.serializers import ProfileSerializer
from seven23.models.currency.models import Currency
from seven23.models.identity.models import ShelluiIdentity
from seven23.models.vault.models import VaultKeySlot
from seven23.tests.shellui_tokens import ShelluiApiTestMixin

User = get_user_model()


class ApiUsersTest(ShelluiApiTestMixin, TestCase):
    """Bearer-authenticated profile endpoints."""

    def setUp(self):
        super().setUp()
        self.headers = self.keys.authorization(
            sub='profile-user',
            email='profile@seven23.test',
            user_metadata={'is_company_owner': False, 'is_staff': True},
        )
        created = self.client.get('/api/v1/user/', **self.headers)
        self.assertEqual(created.status_code, status.HTTP_200_OK)
        self.user = User.objects.get(email='profile@seven23.test')

    def test_get_profile(self):
        response = self.client.get('/api/v1/user/', **self.headers)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['id'], self.user.id)
        self.assertEqual(data['email'], 'profile@seven23.test')
        self.assertEqual(data['avatar'], 'NONE')
        self.assertIs(data['auto_sync'], True)
        self.assertIs(data['key_verified'], False)
        self.assertIs(data['shellui_is_staff'], True)
        self.assertIs(data['shellui_is_company_owner'], False)
        self.assertNotIn('is_staff', data)
        self.assertNotIn('is_company_owner', data)
        self.assertFalse(self.user.is_staff)
        self.assertIs(data['has_vault'], False)

    def test_patch_profile_fields(self):
        response = self.client.patch(
            '/api/v1/user/',
            {
                'first_name': 'Grace',
                'avatar': 'NOMADLIST',
                'auto_sync': False,
                'key_verified': True,
                'social_networks': '[]',
            },
            format='json',
            **self.headers,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Grace')
        self.assertEqual(self.user.profile.avatar, 'NOMADLIST')
        self.assertIs(self.user.profile.auto_sync, False)
        self.assertIs(self.user.profile.key_verified, True)
        self.assertIs(response.json()['key_verified'], True)
        self.assertEqual(self.user.profile.social_networks, '[]')

    def test_flat_key_verified_updates_only_the_caller(self):
        other = User.objects.create_user('other-profile', 'other-profile@seven23.test')
        response = self.client.patch(
            '/api/v1/user/',
            {'key_verified': True},
            format='json',
            **self.headers,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIs(response.json()['key_verified'], True)
        self.user.profile.refresh_from_db()
        other.profile.refresh_from_db()
        self.assertIs(self.user.profile.key_verified, True)
        self.assertIs(other.profile.key_verified, False)

        cleared = self.client.patch(
            '/api/v1/user/',
            {'key_verified': False},
            format='json',
            **self.headers,
        )
        self.assertIs(cleared.json()['key_verified'], False)

    def test_nested_profile_body_does_not_set_key_verified(self):
        response = self.client.patch(
            '/api/v1/user/',
            {'profile': {'key_verified': True}},
            format='json',
            **self.headers,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIs(response.json()['key_verified'], False)
        self.user.profile.refresh_from_db()
        self.assertIs(self.user.profile.key_verified, False)

    def test_serializer_refuses_another_users_key_verified(self):
        other = User.objects.create_user('victim-profile', 'victim-profile@seven23.test')
        wsgi_request = APIRequestFactory().patch(
            '/api/v1/user/',
            {'key_verified': True},
            format='json',
        )
        force_authenticate(wsgi_request, user=self.user)
        request = Request(wsgi_request)
        self.assertEqual(request.user.pk, self.user.pk)
        serializer = UserProfileSerializer(
            other,
            data={'key_verified': True},
            partial=True,
            context={'request': request},
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        with self.assertRaises(PermissionDenied):
            serializer.save()
        other.profile.refresh_from_db()
        self.assertIs(other.profile.key_verified, False)

        profile_serializer = ProfileSerializer(
            other.profile,
            data={'key_verified': True},
            partial=True,
            context={'request': request},
        )
        self.assertTrue(profile_serializer.is_valid(), profile_serializer.errors)
        with self.assertRaises(PermissionDenied):
            profile_serializer.save()
        other.profile.refresh_from_db()
        self.assertIs(other.profile.key_verified, False)

    def test_patch_rejects_unknown_avatar(self):
        response = self.client.patch(
            '/api/v1/user/',
            {'avatar': 'PHOTO'},
            format='json',
            **self.headers,
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_delete_removes_seven23_data_without_a_password(self):
        currency = Currency.objects.create(name='Euro', sign='€', code='EUR')
        Account.objects.create(owner=self.user, name='Cash', currency=currency)
        VaultKeySlot.objects.create(
            user=self.user,
            kind=VaultKeySlot.KIND_RECOVERY_KEY,
            label='Paper',
            salt='salt',
            iv='iv',
            wrapped_key='wrapped',
        )
        user_id = self.user.id
        response = self.client.delete(
            '/api/v1/user/delete',
            {'password': 'ignored'},
            format='json',
            **self.headers,
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.content, b'')
        self.assertFalse(User.objects.filter(id=user_id).exists())
        self.assertFalse(Account.objects.filter(owner_id=user_id).exists())
        self.assertFalse(VaultKeySlot.objects.filter(user_id=user_id).exists())
        self.assertFalse(ShelluiIdentity.objects.filter(user_id=user_id).exists())

    def test_delete_requires_a_recent_sign_in(self):
        stale = self.keys.authorization(
            sub='profile-user',
            email='profile@seven23.test',
            auth_time=int(time.time()) - 600,
        )
        response = self.client.delete('/api/v1/user/', **stale)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(User.objects.filter(id=self.user.id).exists())
        missing = self.keys.authorization(
            sub='profile-user',
            email='profile@seven23.test',
            drop=('auth_time',),
        )
        response = self.client.delete('/api/v1/user/delete', **missing)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(User.objects.filter(id=self.user.id).exists())

    def test_unauthenticated_profile_is_rejected(self):
        response = APIClient().get('/api/v1/user/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
