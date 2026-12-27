"""Contract tests for /api/v1/user/ and /api/v1/user/delete."""

from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.test import APIClient

from seven23.tests.contracts.v2.base import ApiContractTestCase
from seven23.tests.contracts.v2.schemas import USER_V2


class UserDeleteContractTest(ApiContractTestCase):
    def test_delete_user_without_password(self):
        user_id = self.user.id
        response = self.client.delete('/api/v1/user/delete')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(User.objects.filter(id=user_id).exists())

    def test_delete_user_ignores_a_password_field(self):
        user_id = self.user.id
        response = self.client.delete(
            '/api/v1/user/delete',
            {'password': 'not-checked'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(User.objects.filter(id=user_id).exists())

    def test_delete_user_slash_alias(self):
        response = self.client.delete('/api/v1/user/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(User.objects.filter(id=self.user.id).exists())

    def test_delete_user_unauthenticated(self):
        client = APIClient()
        response = client.delete('/api/v1/user/delete')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertTrue(User.objects.filter(id=self.user.id).exists())

    def test_patch_profile_shape(self):
        response = self.client.patch(
            '/api/v1/user/',
            {
                'first_name': 'Ada',
                'avatar': 'GRAVATAR',
                'auto_sync': False,
                'key_verified': True,
                'social_networks': '{"mastodon":"@ada"}',
                'email': 'should-not-change@seven23.test',
                'shellui_is_staff': True,
                'shellui_is_company_owner': True,
            },
            format='json',
        )
        data = self.assertJsonResponse(response, USER_V2)
        self.assertEqual(data['first_name'], 'Ada')
        self.assertEqual(data['avatar'], 'GRAVATAR')
        self.assertIs(data['auto_sync'], False)
        self.assertIs(data['key_verified'], True)
        self.user.profile.refresh_from_db()
        self.assertIs(self.user.profile.key_verified, True)
        self.assertEqual(data['social_networks'], '{"mastodon":"@ada"}')
        self.assertEqual(data['email'], self.user.email)
        self.assertIs(data['shellui_is_staff'], False)
        self.assertIs(data['shellui_is_company_owner'], False)
