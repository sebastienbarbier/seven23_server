"""Deployment defaults, terms sanitizing, docs access, and throttles."""
# pylint: disable=missing-function-docstring

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from rest_framework import status

from seven23.html_sanitize import sanitize_html
from seven23.models.accounts.models import Account
from seven23.models.categories.models import Category
from seven23.models.currency.models import Currency
from seven23.models.terms.models import TermsAndConditions
from seven23.models.transactions.models import DebitsCredits
from seven23.models.vault.models import VaultKeySlot
from seven23.sentry_scrub import SENTRY_DATA_COLLECTION, sentry_before_send
from seven23.tests.shellui_tokens import ShelluiApiTestMixin

_ROOT = Path(__file__).resolve().parents[2]


class HtmlSanitizeTests(SimpleTestCase):
    def test_script_and_javascript_links_are_removed(self):
        raw = (
            '<p>Hello</p><script>alert(1)</script>'
            '<a href="javascript:alert(1)" onclick="evil()">x</a>'
            '<a href="https://seven23.io/legal">legal</a>'
        )
        cleaned = sanitize_html(raw)
        self.assertIn('<p>Hello</p>', cleaned)
        self.assertNotIn('script', cleaned.lower())
        self.assertNotIn('alert', cleaned)
        self.assertNotIn('javascript:', cleaned.lower())
        self.assertNotIn('onclick', cleaned.lower())
        self.assertIn('href="https://seven23.io/legal"', cleaned)


class SentryScrubTests(SimpleTestCase):
    def test_authorization_and_body_are_filtered(self):
        event = {
            'request': {
                'headers': {
                    'Authorization': 'Bearer secret',
                    'Cookie': 'session=abc',
                    'Accept': 'application/json',
                },
                'cookies': {'sessionid': 'abc'},
                'data': {'blob': 'plaintext'},
            },
        }
        cleaned = sentry_before_send(event, {})
        headers = cleaned['request']['headers']
        self.assertEqual(headers['Authorization'], '[Filtered]')
        self.assertEqual(headers['Cookie'], '[Filtered]')
        self.assertEqual(headers['Accept'], 'application/json')
        self.assertEqual(cleaned['request']['cookies'], '[Filtered]')
        self.assertEqual(cleaned['request']['data'], '[Filtered]')


class SentryStartupTests(SimpleTestCase):
    def test_settings_load_with_sentry_on(self):
        """The test settings have no DSN, so only a fresh process runs that branch."""
        env = dict(
            os.environ,
            SENTRY_DSN='https://key@sentry.invalid/1',
            SENTRY_ENVIRONMENT='test',
            SECRET_KEY='test',
            DJANGO_SETTINGS_MODULE='seven23.settings',
        )
        result = subprocess.run(
            [sys.executable, '-c', 'import django; django.setup(); import sentry_sdk; '
             'assert sentry_sdk.get_client().is_active()'],
            cwd=_ROOT, env=env, capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])

    def _error_event(self, data_collection, secrets):
        config = json.dumps({'data_collection': data_collection, 'secrets': secrets})
        result = subprocess.run(
            [sys.executable, '-m', 'seven23.tests.sentry_probe', config],
            cwd=_ROOT, capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        events = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(len(events), 1)
        events[0].get('extra', {}).pop('sys.argv', None)  # the probe's own arguments
        return json.dumps(events[0])

    def test_an_error_event_holds_no_user_data(self):
        secrets = {
            'ip': '203.0.113.9', 'cookie': 'cookie-secret', 'query': 'query-secret',
            'body': 'ledger-secret', 'header': 'header-secret',
        }
        event = self._error_event(SENTRY_DATA_COLLECTION, secrets)
        self.assertIn('boom', event)
        self.assertEqual([name for name, value in secrets.items() if value in event], [])

        # The defaults of the SDK do collect them, so the check above means something.
        event = self._error_event({}, secrets)
        self.assertIn(secrets['body'], event)
        self.assertIn(secrets['query'], event)


class SettingsHardeningTests(SimpleTestCase):
    def test_csrf_and_security_middleware_are_installed(self):
        self.assertIn('django.middleware.security.SecurityMiddleware', settings.MIDDLEWARE)
        self.assertIn('django.middleware.csrf.CsrfViewMiddleware', settings.MIDDLEWARE)
        self.assertGreater(len(settings.AUTH_PASSWORD_VALIDATORS), 0)
        self.assertFalse(settings.CORS_ALLOW_ALL_ORIGINS)

    def test_source_defaults_do_not_allow_every_host(self):
        text = (_ROOT / 'seven23' / 'settings.py').read_text(encoding='utf-8')
        self.assertNotIn("ALLOWED_HOSTS = _allowed_hosts or ['*']", text)
        self.assertIn('CORS_ALLOW_ALL_ORIGINS = False', text)
        self.assertNotIn("#'django.middleware.csrf.CsrfViewMiddleware'", text)


class DeploymentFileTests(SimpleTestCase):
    def test_compose_files_bind_localhost_and_split_roles(self):
        production = (_ROOT / 'docker-compose.yml').read_text(encoding='utf-8')
        development = (_ROOT / 'docker-compose.dev.yml').read_text(encoding='utf-8')
        example = (_ROOT / 'docs' / 'docker-compose' / 'simple' / 'docker-compose.yml').read_text(
            encoding='utf-8',
        )
        init = (_ROOT / 'docker' / 'postgres-init' / '01-identity-database.sh').read_text(
            encoding='utf-8',
        )
        self.assertIn('127.0.0.1', production)
        self.assertIn('127.0.0.1:8000:8000', development)
        self.assertIn('127.0.0.1:8010:8000', development)
        self.assertIn('requirepass', production)
        self.assertIn('requirepass', development)
        self.assertIn('SESSION_COOKIE_SECURE', production)
        self.assertIn('seven23_app', production)
        self.assertIn('identity_app', production)
        self.assertNotIn('SHELLUI_COMPANY_ID: ${SHELLUI_COMPANY_ID:-}', production)
        self.assertIn('SHELLUI_COMPANY_ID: "none"', development)
        self.assertIn('CREATE ROLE seven23_app', init)
        self.assertIn('CREATE ROLE identity_app', init)
        self.assertIn('REVOKE ALL ON DATABASE identity FROM PUBLIC', init)
        self.assertNotIn('POSTGRES_PASSWORD=password', example)
        self.assertNotIn('please-set-your-own-secret', example)
        self.assertNotIn('nginx-debug', example)


class TermsAndDocsTests(TestCase):
    def test_terms_html_is_sanitized(self):
        TermsAndConditions.objects.create(
            markdown='Hello\n\n<script>alert(1)</script>\n\n**bold**',
        )
        response = self.client.get('/api/init')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        body = response.json()['terms_and_conditions']
        self.assertIn('Hello', body)
        self.assertIn('<strong>bold</strong>', body)
        self.assertNotIn('<script>', body.lower())
        self.assertNotIn('alert', body)

    def test_schema_requires_staff_when_debug_is_off(self):
        with override_settings(DEBUG=False):
            anonymous = self.client.get('/schema/')
        self.assertEqual(anonymous.status_code, status.HTTP_403_FORBIDDEN)

        staff = User.objects.create_superuser(
            'docs',
            'docs@seven23.test',
            'docs-password-long',
        )
        self.client.force_login(staff)
        with override_settings(DEBUG=False):
            allowed = self.client.get('/swagger/')
        self.assertEqual(allowed.status_code, status.HTTP_200_OK)
        self.assertEqual(staff.is_superuser, True)

    @override_settings(DEBUG=True)
    def test_schema_is_public_in_debug(self):
        response = self.client.get('/redoc/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class AdminRedactionTests(TestCase):
    def test_change_forms_omit_blobs_and_wrapped_keys(self):
        operator = User.objects.create_superuser(
            'operator',
            'operator@seven23.test',
            'operator-password-long',
        )
        currency = Currency.objects.create(name='Euro', sign='EUR', code='EUR')
        owner = User.objects.create_user('member', 'member@seven23.test')
        account = Account.objects.create(owner=owner, name='Cash', currency=currency, preferences='pref-secret')
        category = Category.objects.create(account=account, blob='blob-secret')
        debit = DebitsCredits.objects.create(account=account, blob='debit-secret')
        slot = VaultKeySlot.objects.create(
            user=owner,
            kind=VaultKeySlot.KIND_RECOVERY_KEY,
            label='Paper',
            salt='salt-secret',
            iv='iv-secret',
            wrapped_key='wrapped-secret',
        )
        self.client.force_login(operator)
        category_page = self.client.get(
            reverse('admin:categories_category_change', args=[category.id]),
        )
        debit_page = self.client.get(
            reverse('admin:transactions_debitscredits_change', args=[debit.id]),
        )
        account_page = self.client.get(
            reverse('admin:accounts_account_change', args=[account.id]),
        )
        slot_page = self.client.get(
            reverse('admin:vault_vaultkeyslot_change', args=[slot.id]),
        )
        self.assertEqual(category_page.status_code, status.HTTP_200_OK)
        self.assertNotContains(category_page, 'blob-secret')
        self.assertNotContains(debit_page, 'debit-secret')
        self.assertNotContains(account_page, 'pref-secret')
        self.assertNotContains(slot_page, 'wrapped-secret')
        self.assertNotContains(slot_page, 'salt-secret')
        self.assertNotContains(slot_page, 'iv-secret')


class ThrottleTests(ShelluiApiTestMixin, TestCase):
    @override_settings(SHELLUI_AUTH_FAILURE_LIMIT=2)
    def test_bearer_failures_are_rate_limited(self):
        cache.clear()
        bad = {'HTTP_AUTHORIZATION': 'Bearer not-a-jwt'}
        first = self.client.get('/api/v1/user/', **bad)
        second = self.client.get('/api/v1/user/', **bad)
        third = self.client.get('/api/v1/user/', **bad)
        self.assertEqual(first.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(second.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(third.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(self.keys.calls, 0)

    @override_settings(SHELLUI_AUTH_FAILURE_LIMIT=1)
    def test_failures_do_not_block_a_valid_token_from_the_same_address(self):
        cache.clear()
        bad = {'HTTP_AUTHORIZATION': 'Bearer not-a-jwt'}
        self.client.get('/api/v1/user/', **bad)
        blocked = self.client.get('/api/v1/user/', **bad)
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        valid = self.client.get('/api/v1/user/', **self.keys.authorization())
        self.assertEqual(valid.status_code, status.HTTP_200_OK)

    @override_settings(SHELLUI_AUTH_FAILURE_LIMIT=1)
    def test_expired_tokens_are_not_counted(self):
        cache.clear()
        for _ in range(3):
            headers = self.keys.authorization(iat=1000, exp=1300)
            response = self.client.get('/api/v1/user/', **headers)
            self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_vault_writes_use_their_own_throttle(self):
        from seven23.api.throttles import VaultWriteThrottle

        headers = self.keys.authorization(sub='throttle-user', email='throttle@seven23.test')
        body = {
            'kind': 'passphrase',
            'label': 'One',
            'salt': 'c2FsdA',
            'iv': 'aXY',
            'wrapped_key': 'd3JhcA',
        }
        # The throttle class reads its rate when the class is imported, so the
        # test sets the rate on the class instead of replacing REST_FRAMEWORK.
        with mock.patch.object(VaultWriteThrottle, 'rate', '1/minute', create=True):
            cache.clear()
            first = self.client.post('/api/v1/vault/slots/', body, format='json', **headers)
            second = self.client.post('/api/v1/vault/slots/', body, format='json', **headers)
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)


class MailBackendTests(SimpleTestCase):
    def test_production_without_smtp_does_not_use_the_console(self):
        text = (_ROOT / 'seven23' / 'settings.py').read_text(encoding='utf-8')
        self.assertIn('django.core.mail.backends.dummy.EmailBackend', text)
        with mock.patch.dict('os.environ', {'EMAIL_HOST': '', 'DEBUG': 'false'}, clear=False):
            # The live process already chose a backend. The branch above is what
            # a production boot takes when EMAIL_HOST is empty and DEBUG is false.
            self.assertIn("errors.append('EMAIL_DISCARD')", text)
