"""Contract tests for GET /api/init."""

from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient

from seven23.tests.contracts.v2.base import ApiContractTestCase
from seven23.tests.contracts.v2.schemas import INIT_V2
from seven23 import settings


class InitContractTest(ApiContractTestCase):
    def test_init_anonymous_shape(self):
        client = APIClient()
        response = client.get('/api/init')
        data = self.assertJsonResponse(response, INIT_V2)
        self.assertApiVersionContract(data)
        self.assertEqual(data['version'], settings.VERSION)
        self.assertTrue(data['version'].startswith('2.'))
        self.assertIs(data['saas'], False)
        self.assertIs(data['subscription'], False)
        self.assertEqual(data['allow_account_creation'], settings.ALLOW_ACCOUNT_CREATION)
        self.assertEqual(data['shellui']['identity_url'], settings.SHELLUI_ISSUER)
        self.assertEqual(data['shellui']['company_id'], settings.SHELLUI_COMPANY_ID)
        self.assertEqual(data['shellui']['admin_url'], settings.SHELLUI_ADMIN_URL)

    def test_init_authenticated_shape(self):
        response = self.client.get('/api/init')
        data = self.assertJsonResponse(response, INIT_V2)
        self.assertApiVersionContract(data)

    def test_init_content_type_is_json(self):
        response = self.client.get('/api/init')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('application/json', response['Content-Type'])

    def test_init_rejects_post(self):
        response = self.client.post('/api/init', {}, format='json')
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    @override_settings(
        SHELLUI_COMPANY_ID=None,
        SHELLUI_ADMIN_URL='http://identity.local/admin/',
        SHELLUI_ISSUER='http://identity.local',
    )
    def test_init_shellui_overrides_for_self_hosting(self):
        response = self.client.get('/api/init')
        data = self.assertJsonResponse(response, INIT_V2)
        self.assertIsNone(data['shellui']['company_id'])
        self.assertEqual(data['shellui']['identity_url'], 'http://identity.local')
        self.assertEqual(data['shellui']['admin_url'], 'http://identity.local/admin/')
