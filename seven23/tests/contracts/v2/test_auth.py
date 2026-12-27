"""Contract tests for removed v1 password auth and the Bearer user shape."""

from django.urls import Resolver404, resolve
from rest_framework import status
from rest_framework.test import APIClient

from seven23.tests.contracts.v2.base import ApiContractTestCase
from seven23.tests.contracts.v2.schemas import DRF_DETAIL_V1, USER_V2
from seven23.tests.contracts.shapes import assert_json_shape


_REMOVED = (
    '/api/api-token-auth',
    '/api/v1/rest-auth/login/',
    '/api/v1/rest-auth/logout/',
    '/api/v1/rest-auth/user/',
    '/api/v1/rest-auth/password/change/',
    '/api/v1/rest-auth/password/reset/',
    '/api/v1/rest-auth/registration/',
    '/api/v1/users/token',
    '/api/v1/users/email',
    '/api/accounts/login/',
)


class RemovedPasswordAuthContractTest(ApiContractTestCase):
    def test_password_auth_routes_are_gone(self):
        for path in _REMOVED:
            with self.subTest(path=path):
                with self.assertRaises(Resolver404):
                    resolve(path)
                response = APIClient().post(path, {}, format='json')
                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_legacy_token_header_is_not_authenticated(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION='Token legacy-token')
        response = client.get('/api/v1/user/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        assert_json_shape(response.json(), DRF_DETAIL_V1)


class UserProfileContractTest(ApiContractTestCase):
    def test_user_profile_shape(self):
        response = self.client.get('/api/v1/user/')
        data = self.assertJsonResponse(response, USER_V2)
        self.assertEqual(data['id'], self.user.id)
        self.assertEqual(data['email'], self.user.email)
        self.assertIs(data['shellui_is_company_owner'], False)
        self.assertIs(data['shellui_is_staff'], False)
        self.assertNotIn('is_staff', data)
        self.assertNotIn('is_company_owner', data)
        self.assertIs(data['has_vault'], False)
