"""Shellui JWT validation, v1 email linking, and middleware authentication."""
# Test names describe the case. Method docstrings would repeat them.
# pylint: disable=missing-function-docstring

import time
from datetime import timedelta
from unittest import mock

import jwt
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework import status

from seven23.auth.jwks import JwksCache, UnknownSigningKey, clear_jwks_cache
from seven23.models.identity.linking import AmbiguousEmailLink, resolve_user
from seven23.models.identity.models import ShelluiIdentity
from seven23.shellui_config import company_ids_match, normalize_company_id
from seven23.tests.shellui_tokens import ShelluiApiTestMixin, ShelluiKeySet

User = get_user_model()


class CompanyIdTests(SimpleTestCase):
    """Integer and string company ids compare as the same tenant."""
    def test_integer_and_string_forms_match(self):
        self.assertEqual(normalize_company_id('8'), 8)
        self.assertEqual(normalize_company_id(' 8 '), 8)
        self.assertEqual(normalize_company_id(8), 8)
        self.assertEqual(normalize_company_id('08'), 8)
        self.assertTrue(company_ids_match(8, '8'))
        self.assertTrue(company_ids_match('8', 8))
        self.assertTrue(company_ids_match(8, '08'))

    def test_empty_disables_the_filter(self):
        self.assertIsNone(normalize_company_id(''))
        self.assertIsNone(normalize_company_id('   '))
        self.assertIsNone(normalize_company_id(None))
        self.assertIsNone(normalize_company_id(True))
        self.assertTrue(company_ids_match(None, None))
        self.assertTrue(company_ids_match('', 99))

    def test_mismatch_and_non_numeric_ids(self):
        self.assertFalse(company_ids_match(8, 9))
        self.assertFalse(company_ids_match(8, None))
        self.assertFalse(company_ids_match(8, True))
        self.assertEqual(normalize_company_id('acme'), 'acme')
        self.assertTrue(company_ids_match('acme', 'acme'))
        self.assertFalse(company_ids_match('acme', 'other'))


class JwksCacheTests(SimpleTestCase):
    """JWKS refresh on an unknown kid and after the cache lifespan."""
    def test_unknown_kid_refreshes_and_lifespan_expires(self):
        keyset = ShelluiKeySet()
        clock = {'now': 0.0}
        cache = JwksCache(
            url='https://identity.test/jwks.json',
            fetch=keyset.fetch,
            lifespan=10,
            clock=lambda: clock['now'],
        )
        self.assertEqual(cache.get_key('test-key') is not None, True)
        self.assertEqual(keyset.calls, 1)
        cache.get_key('test-key')
        self.assertEqual(keyset.calls, 1)

        keyset.document = {'keys': [keyset.jwk('test-key'), keyset.jwk('next')]}
        self.assertEqual(cache.get_key('next') is not None, True)
        self.assertEqual(keyset.calls, 2)

        clock['now'] = 11
        cache.get_key('test-key')
        self.assertEqual(keyset.calls, 3)

        keyset.document = {'keys': [keyset.jwk('test-key')]}
        with self.assertRaises(UnknownSigningKey):
            cache.get_key('missing')
        self.assertEqual(keyset.calls, 4)


class ShelluiAuthTests(ShelluiApiTestMixin, TestCase):
    """HTTP checks for Bearer tokens. The JWKS never leaves the process."""

    def test_valid_token_creates_a_user(self):
        response = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(
                sub='new-subject',
                email='New.Person@seven23.test',
                user_metadata={'is_company_owner': True, 'is_staff': True},
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['email'], 'New.Person@seven23.test')
        self.assertIs(data['is_company_owner'], True)
        self.assertIs(data['is_staff'], True)
        self.assertIs(data['has_vault'], False)
        user = User.objects.get(email='New.Person@seven23.test')
        self.assertFalse(user.has_usable_password())
        identity = ShelluiIdentity.objects.get(user=user)
        self.assertEqual(identity.issuer, settings.SHELLUI_ISSUER)
        self.assertEqual(identity.sub, 'new-subject')
        self.assertTrue(user.username)

    def test_jwks_is_cached_across_requests(self):
        headers = self.keys.authorization(sub='cached-user', email='cached@seven23.test')
        self.assertEqual(self.client.get('/api/v1/user/', **headers).status_code, 200)
        self.assertEqual(self.client.get('/api/v1/user/', **headers).status_code, 200)
        self.assertEqual(self.keys.calls, 1)
        self.assertEqual(User.objects.filter(email='cached@seven23.test').count(), 1)

    def test_unknown_kid_refreshes_jwks(self):
        ok = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='known', email='known@seven23.test'),
        )
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        self.assertEqual(self.keys.calls, 1)

        other = jwt.encode(
            {
                'iss': settings.SHELLUI_ISSUER,
                'aud': settings.SHELLUI_AUDIENCE,
                'exp': int(time.time()) + 60,
                'iat': int(time.time()),
                'jti': 'other-jti',
                'sub': 'other-sub',
                'token_type': 'access',
                'email': 'other@seven23.test',
                'company_id': settings.SHELLUI_COMPANY_ID,
            },
            self.keys.private,
            algorithm='RS256',
            headers={'kid': 'missing'},
        )
        missing = self.client.get('/api/v1/user/', HTTP_AUTHORIZATION=f'Bearer {other}')
        self.assertEqual(missing.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(missing.json()['detail'], 'Unknown signing key.')
        self.assertEqual(self.keys.calls, 2)
        self.assertFalse(User.objects.filter(email='other@seven23.test').exists())

    def test_key_rotation_accepts_a_newly_published_kid(self):
        self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='before', email='before@seven23.test'),
        )
        self.keys.document = {'keys': [self.keys.jwk('test-key'), self.keys.jwk('next')]}
        rotated = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='after', email='after@seven23.test', kid='next'),
        )
        self.assertEqual(rotated.status_code, status.HTTP_200_OK)
        self.assertEqual(self.keys.calls, 2)

    def _assert_rejected(self, detail, **token_kwargs):
        response = self.client.get('/api/v1/user/', **self.keys.authorization(**token_kwargs))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED, response.content)
        self.assertEqual(response.json()['detail'], detail)
        return response

    def test_expired_token_is_rejected(self):
        self._assert_rejected('Token has expired.', exp=int(time.time()) - 30)

    def test_wrong_issuer_is_rejected(self):
        self._assert_rejected('Invalid issuer.', iss='https://evil.example')

    def test_wrong_audience_is_rejected(self):
        self._assert_rejected('Invalid audience.', aud='not-shellui')

    def test_wrong_company_id_is_rejected(self):
        self._assert_rejected('Invalid company.', company_id=9)

    def test_string_company_id_matches_integer_setting(self):
        response = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(
                sub='company-string',
                email='company-string@seven23.test',
                company_id='8',
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        padded = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(
                sub='company-padded',
                email='company-padded@seven23.test',
                company_id='08',
            ),
        )
        self.assertEqual(padded.status_code, status.HTTP_200_OK)

    def test_wrong_token_type_is_rejected(self):
        self._assert_rejected('Invalid token type.', token_type='refresh')
        self._assert_rejected('Invalid token type.', token_type='app_access')

    def test_missing_jti_and_iat_are_rejected(self):
        self._assert_rejected('Invalid token.', drop=('jti',))
        self._assert_rejected('Invalid token.', drop=('iat',))

    def test_future_iat_is_rejected(self):
        later = int(time.time()) + 3600
        self._assert_rejected('Invalid issued-at time.', iat=later, exp=later + 60)

    def test_hs256_token_is_rejected(self):
        now = int(time.time())
        token = jwt.encode(
            {
                'iss': settings.SHELLUI_ISSUER,
                'aud': settings.SHELLUI_AUDIENCE,
                'exp': now + 60,
                'iat': now,
                'jti': 'hs',
                'sub': 'hs-user',
                'token_type': 'access',
                'company_id': settings.SHELLUI_COMPANY_ID,
            },
            'secret',
            algorithm='HS256',
            headers={'kid': 'test-key'},
        )
        response = self.client.get('/api/v1/user/', HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.json()['detail'], 'Invalid token.')

    def test_legacy_token_scheme_is_anonymous(self):
        response = self.client.get('/api/v1/accounts', HTTP_AUTHORIZATION='Token abc')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

class ShelluiLinkingTests(ShelluiApiTestMixin, TestCase):
    """v1 email linking: one match, duplicates, and new accounts."""

    def test_unique_email_links_the_v1_user(self):
        legacy = User.objects.create_user(
            'legacy',
            'Person@Seven23.test',
            password='v1-password',
        )
        response = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='linked-sub', email='person@seven23.test'),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()['id'], legacy.id)
        self.assertEqual(response.json()['email'], 'person@seven23.test')
        self.assertEqual(ShelluiIdentity.objects.get().user_id, legacy.id)
        self.assertEqual(User.objects.count(), 1)

    def test_duplicate_email_is_not_linked(self):
        User.objects.create_user('one', 'Person@Example.test')
        User.objects.create_user('two', 'person@example.test')
        response = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='ambiguous', email='person@example.test'),
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(
            response.json()['detail'],
            'Multiple unlinked accounts share this email address.',
        )
        self.assertEqual(User.objects.count(), 2)
        self.assertEqual(ShelluiIdentity.objects.count(), 0)
        with self.assertRaises(AmbiguousEmailLink):
            resolve_user(settings.SHELLUI_ISSUER, 'ambiguous', 'person@example.test')

    def test_linked_user_is_not_stolen_by_another_subject(self):
        owner = User.objects.create_user('owner', 'shared@seven23.test')
        ShelluiIdentity.objects.create(
            user=owner,
            issuer=settings.SHELLUI_ISSUER,
            sub='original',
        )
        response = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='second', email='shared@seven23.test'),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotEqual(response.json()['id'], owner.id)
        self.assertEqual(
            ShelluiIdentity.objects.get(sub='original').user_id,
            owner.id,
        )

    def test_one_unlinked_match_is_used_when_another_copy_is_already_linked(self):
        linked = User.objects.create_user('linked', 'dup@seven23.test')
        ShelluiIdentity.objects.create(
            user=linked,
            issuer=settings.SHELLUI_ISSUER,
            sub='already',
        )
        pending = User.objects.create_user('pending', 'DUP@seven23.test')
        response = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='fresh', email='dup@seven23.test'),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()['id'], pending.id)

    def test_username_collision_gets_a_suffix(self):
        User.objects.create_user('person', 'taken-name@seven23.test')
        response = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='suffix-sub', email='person@seven23.test'),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        created = User.objects.get(email='person@seven23.test')
        self.assertNotEqual(created.username, 'person')
        self.assertTrue(created.username.startswith('person-'))

    @override_settings(SHELLUI_COMPANY_ID=None)
    def test_missing_company_filter_accepts_any_company(self):
        clear_jwks_cache()
        self.keys.install()
        open_token = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(
                sub='open-1',
                email='open-1@seven23.test',
                drop=('company_id',),
            ),
        )
        self.assertEqual(open_token.status_code, status.HTTP_200_OK)
        other_company = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(
                sub='open-2',
                email='open-2@seven23.test',
                company_id=99,
            ),
        )
        self.assertEqual(other_company.status_code, status.HTTP_200_OK)

class ShelluiMiddlewareTests(ShelluiApiTestMixin, TestCase):
    """Maintenance mode and last-seen tracking use Bearer authentication."""

    def test_maintenance_allows_only_superusers(self):
        superuser = User.objects.create_superuser(
            'root',
            'root@seven23.test',
            'root-password',
        )
        with mock.patch('seven23.middleware.settings.MAINTENANCE', True):
            blocked = self.client.get('/api/health')
            invalid = self.client.get(
                '/api/init',
                HTTP_AUTHORIZATION='Bearer not-a-jwt',
            )
            member = self.client.get(
                '/api/init',
                **self.keys.authorization(sub='member', email='member@seven23.test'),
            )
            allowed = self.client.get(
                '/api/init',
                **self.keys.authorization(sub='root-sub', email='root@seven23.test'),
            )
        self.assertEqual(blocked.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(invalid.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(member.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(allowed.status_code, status.HTTP_200_OK)
        self.assertTrue(
            ShelluiIdentity.objects.filter(user=superuser, sub='root-sub').exists()
        )

    def test_active_user_middleware_records_the_day(self):
        user = User.objects.create_user('ada', 'ada@seven23.test')
        ShelluiIdentity.objects.create(
            user=user,
            issuer=settings.SHELLUI_ISSUER,
            sub='ada-sub',
        )
        yesterday = timezone.now().date() - timedelta(days=1)
        user.profile.last_api_call = yesterday
        user.profile.save(update_fields=['last_api_call'])

        anonymous = self.client.get('/api/init')
        self.assertEqual(anonymous.status_code, status.HTTP_200_OK)
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.last_api_call, yesterday)

        authed = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='ada-sub', email='ada@seven23.test'),
        )
        self.assertEqual(authed.status_code, status.HTTP_200_OK)
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.last_api_call, timezone.now().date())
