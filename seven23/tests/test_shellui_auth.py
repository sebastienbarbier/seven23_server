"""Shellui JWT validation, v1 email linking, and middleware authentication."""
# Test names describe the case. Method docstrings would repeat them.
# pylint: disable=missing-function-docstring

import threading
import time
from datetime import timedelta
from unittest import mock

import jwt
from django.db import IntegrityError
from requests import RequestException
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework import status

from seven23.auth.jwks import (
    JwksCache,
    JwksError,
    UnknownSigningKey,
    clear_jwks_cache,
    fetch_jwks,
)
from seven23.models.accounts.models import Account
from seven23.models.currency.models import Currency
from seven23.models.identity.linking import (
    AmbiguousEmailLink,
    LinkConflict,
    resolve_user,
    user_after_integrity_error,
)
from seven23.models.identity.models import ShelluiIdentity
from seven23.shellui_config import (
    CompanyFilterError,
    company_ids_match,
    normalize_company_id,
    resolve_company_filter,
)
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

    def test_blank_value_keeps_hosted_company_eight(self):
        issuer = 'https://id.eu.shellui.com'
        self.assertEqual(resolve_company_filter(False, None, issuer), 8)
        self.assertEqual(resolve_company_filter(True, '', issuer), 8)
        self.assertEqual(resolve_company_filter(True, '   ', 'http://localhost:8010'), 8)
        self.assertEqual(resolve_company_filter(True, '8', issuer), 8)

    def test_none_disables_only_a_private_issuer(self):
        self.assertIsNone(resolve_company_filter(True, 'none', 'http://localhost:8010'))
        self.assertIsNone(resolve_company_filter(True, 'off', 'http://identity:8000'))
        with self.assertRaises(CompanyFilterError):
            resolve_company_filter(True, 'none', 'https://id.eu.shellui.com')
        with self.assertRaises(CompanyFilterError):
            resolve_company_filter(True, 'OFF', 'https://id.us.shellui.com')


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
        with self.assertRaises(UnknownSigningKey):
            cache.get_key('next')
        self.assertEqual(keyset.calls, 1)

        clock['now'] = 11
        self.assertIsNotNone(cache.get_key('next'))
        self.assertEqual(keyset.calls, 2)

        keyset.document = {'keys': [keyset.jwk('test-key')]}
        with self.assertRaises(UnknownSigningKey):
            cache.get_key('missing')
        self.assertEqual(keyset.calls, 2)

    def test_fetch_runs_without_the_cache_lock_and_is_single_flight(self):
        keyset = ShelluiKeySet()
        box = {}

        def fetch(url):  # pylint: disable=unused-argument
            acquired = box['cache']._lock.acquire(blocking=False)
            self.assertTrue(acquired)
            box['cache']._lock.release()
            keyset.calls += 1
            time.sleep(0.05)
            return keyset.document

        cache = JwksCache(url='https://identity.test/jwks.json', fetch=fetch, lifespan=10)
        box['cache'] = cache
        errors = []

        def load():
            try:
                cache.get_key('test-key')
            except Exception as exc:  # pylint: disable=broad-exception-caught
                errors.append(exc)

        threads = [threading.Thread(target=load) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=2)
        self.assertEqual(errors, [])
        self.assertEqual(keyset.calls, 1)

    def test_refresh_failure_backs_off(self):
        calls = {'n': 0}

        def fetch(url):  # pylint: disable=unused-argument
            calls['n'] += 1
            raise RequestException('down')

        cache = JwksCache(url='https://identity.test/jwks.json', fetch=fetch, lifespan=10)
        with self.assertRaises(JwksError):
            cache.get_key('test-key')
        with self.assertRaises(JwksError):
            cache.get_key('test-key')
        self.assertEqual(calls['n'], 1)

    def test_redirect_and_oversized_body_are_rejected(self):
        class Response:
            def __init__(self, status_code, chunks):
                self.status_code = status_code
                self._chunks = chunks

            def raise_for_status(self):
                return None

            def iter_content(self, chunk_size):  # pylint: disable=unused-argument
                return iter(self._chunks)

            def close(self):
                return None

        with mock.patch(
            'seven23.auth.jwks.requests.get',
            return_value=Response(302, [b'']),
        ) as get:
            with self.assertRaises(JwksError):
                fetch_jwks('http://identity.test/jwks.json')
        self.assertIs(get.call_args.kwargs['allow_redirects'], False)
        self.assertEqual(get.call_args.kwargs['timeout'], (2, 5))

        huge = b'{' + (b' ' * 70000) + b'}'
        with mock.patch(
            'seven23.auth.jwks.requests.get',
            return_value=Response(200, [huge]),
        ):
            with self.assertRaises(JwksError):
                fetch_jwks('http://identity.test/jwks.json')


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
        self.assertIs(data['shellui_is_company_owner'], True)
        self.assertIs(data['shellui_is_staff'], True)
        self.assertNotIn('is_staff', data)
        self.assertNotIn('is_company_owner', data)
        user = User.objects.get(email='New.Person@seven23.test')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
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
        self.assertEqual(self.keys.calls, 1)
        self.assertFalse(User.objects.filter(email='other@seven23.test').exists())

    def test_fresh_cache_does_not_fetch_a_new_kid(self):
        self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='before', email='before@seven23.test'),
        )
        self.keys.document = {'keys': [self.keys.jwk('test-key'), self.keys.jwk('next')]}
        rotated = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='after', email='after@seven23.test', kid='next'),
        )
        self.assertEqual(rotated.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(rotated.json()['detail'], 'Unknown signing key.')
        self.assertEqual(self.keys.calls, 1)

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

    def test_long_lived_token_is_rejected(self):
        now = int(time.time())
        self._assert_rejected('Token lifetime is too long.', iat=now, exp=now + 901)
        accepted = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(
                sub='short-lived',
                email='short-lived@seven23.test',
                iat=now,
                exp=now + 900,
            ),
        )
        self.assertEqual(accepted.status_code, status.HTTP_200_OK)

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
            resolve_user(
                settings.SHELLUI_ISSUER,
                'ambiguous',
                'person@example.test',
                email_verified=True,
            )

    def test_duplicate_email_links_the_only_user_with_accounts(self):
        User.objects.create_user('empty', 'person@example.test')
        owner = User.objects.create_user('owner', 'Person@example.test')
        currency = Currency.objects.create(name='Euro', sign='EUR')
        Account.objects.create(owner=owner, name='Main', currency=currency)
        linked = resolve_user(
            settings.SHELLUI_ISSUER, 'dup', 'person@example.test', email_verified=True,
        )
        self.assertEqual(linked, owner)

    def test_duplicate_email_with_two_owners_is_refused(self):
        currency = Currency.objects.create(name='Euro', sign='EUR')
        for name in ('one', 'two'):
            user = User.objects.create_user(name, 'person@example.test')
            Account.objects.create(owner=user, name='Main', currency=currency)
        with self.assertRaises(AmbiguousEmailLink):
            resolve_user(
                settings.SHELLUI_ISSUER, 'dup', 'person@example.test', email_verified=True,
            )

    def test_unverified_email_of_a_user_with_accounts_is_refused(self):
        legacy = User.objects.create_user('legacy', 'person@seven23.test')
        currency = Currency.objects.create(name='Euro', sign='EUR')
        Account.objects.create(owner=legacy, name='Main', currency=currency)
        for options in ({'email_verified': False}, {'drop': ('email_verified',)}):
            response = self.client.get(
                '/api/v1/user/',
                **self.keys.authorization(sub='person', email='Person@seven23.test', **options),
            )
            self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
            self.assertIn('not verified', response.json()['detail'])
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(ShelluiIdentity.objects.count(), 0)

        # The same person proves the address later and gets the data.
        response = self.client.get(
            '/api/v1/user/', **self.keys.authorization(sub='person', email='person@seven23.test'),
        )
        self.assertEqual(response.json()['id'], legacy.id)

    def test_unverified_email_does_not_adopt_a_v1_user(self):
        legacy = User.objects.create_user('legacy', 'victim@seven23.test', password='v1-password')
        missing = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(
                sub='unverified',
                email='victim@seven23.test',
                email_verified=False,
            ),
        )
        dropped = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(
                sub='no-claim',
                email='victim@seven23.test',
                drop=('email_verified',),
            ),
        )
        self.assertEqual(missing.status_code, status.HTTP_200_OK)
        self.assertEqual(dropped.status_code, status.HTTP_200_OK)
        self.assertNotEqual(missing.json()['id'], legacy.id)
        self.assertNotEqual(dropped.json()['id'], legacy.id)
        self.assertFalse(ShelluiIdentity.objects.filter(user=legacy).exists())
        legacy.refresh_from_db()
        self.assertTrue(legacy.has_usable_password())

    def test_string_true_is_not_a_verified_email(self):
        legacy = User.objects.create_user('legacy', 'stringy@seven23.test')
        response = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(
                sub='string-verified',
                email='stringy@seven23.test',
                email_verified='true',
            ),
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotEqual(response.json()['id'], legacy.id)
        self.assertFalse(ShelluiIdentity.objects.filter(user=legacy).exists())

    def test_staff_and_superuser_are_not_adopted(self):
        staff = User.objects.create_user('ops', 'ops@seven23.test')
        staff.is_staff = True
        staff.save(update_fields=['is_staff'])
        superuser = User.objects.create_superuser(
            'root',
            'root@seven23.test',
            'root-password-long',
        )
        staff_response = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='staff-ext', email='ops@seven23.test'),
        )
        root_response = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='root-ext', email='root@seven23.test'),
        )
        self.assertEqual(staff_response.status_code, status.HTTP_200_OK)
        self.assertEqual(root_response.status_code, status.HTTP_200_OK)
        self.assertNotEqual(staff_response.json()['id'], staff.id)
        self.assertNotEqual(root_response.json()['id'], superuser.id)
        self.assertFalse(ShelluiIdentity.objects.filter(user=staff).exists())
        self.assertFalse(ShelluiIdentity.objects.filter(user=superuser).exists())
        self.assertFalse(User.objects.get(pk=staff_response.json()['id']).is_staff)
        self.assertFalse(User.objects.get(pk=root_response.json()['id']).is_superuser)

    def test_verified_email_change_updates_only_when_the_address_is_free(self):
        self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='mover', email='old@seven23.test'),
        )
        User.objects.create_user('taken-user', 'taken@seven23.test')
        blocked = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='mover', email='taken@seven23.test'),
        )
        self.assertEqual(blocked.status_code, status.HTTP_200_OK)
        self.assertEqual(blocked.json()['email'], 'old@seven23.test')
        moved = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(sub='mover', email='new@seven23.test'),
        )
        self.assertEqual(moved.json()['email'], 'new@seven23.test')
        unverified = self.client.get(
            '/api/v1/user/',
            **self.keys.authorization(
                sub='mover',
                email='ignored@seven23.test',
                email_verified=False,
            ),
        )
        self.assertEqual(unverified.json()['email'], 'new@seven23.test')

    def test_one_to_one_conflict_is_unauthorized(self):
        legacy = User.objects.create_user('legacy', 'only@seven23.test')
        original = ShelluiIdentity.objects.create

        def boom(*args, **kwargs):
            if kwargs.get('sub') == 'loser':
                raise IntegrityError('user link')
            return original(*args, **kwargs)

        with mock.patch(
            'seven23.models.identity.linking.ShelluiIdentity.objects.create',
            side_effect=boom,
        ):
            response = self.client.get(
                '/api/v1/user/',
                **self.keys.authorization(sub='loser', email='only@seven23.test'),
            )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.json()['detail'], 'Unable to link this account.')
        self.assertFalse(ShelluiIdentity.objects.filter(user=legacy).exists())
        self.assertFalse(ShelluiIdentity.objects.filter(sub='loser').exists())

    def test_same_subject_race_returns_the_winner(self):
        winner = User.objects.create_user('winner', 'winner@seven23.test')
        ShelluiIdentity.objects.create(
            user=winner,
            issuer=settings.SHELLUI_ISSUER,
            sub='same',
        )
        found = user_after_integrity_error(
            settings.SHELLUI_ISSUER,
            'same',
            'renamed@seven23.test',
            True,
        )
        self.assertEqual(found.id, winner.id)
        winner.refresh_from_db()
        self.assertEqual(winner.email, 'renamed@seven23.test')
        with self.assertRaises(LinkConflict):
            user_after_integrity_error(
                settings.SHELLUI_ISSUER,
                'missing',
                'winner@seven23.test',
                True,
            )

    def test_adoption_locks_the_candidate_row(self):
        User.objects.create_user('legacy', 'lock@seven23.test')
        called = {}

        def spy(queryset, *args, **kwargs):  # pylint: disable=unused-argument
            called['yes'] = True
            return queryset

        with mock.patch(
            'seven23.models.identity.linking.connection.features.has_select_for_update',
            True,
        ), mock.patch('django.db.models.query.QuerySet.select_for_update', spy):
            resolve_user(
                settings.SHELLUI_ISSUER,
                'lock-sub',
                'lock@seven23.test',
                email_verified=True,
            )
        self.assertTrue(called.get('yes'))
        self.assertEqual(ShelluiIdentity.objects.get().sub, 'lock-sub')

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
            adopted = self.client.get(
                '/api/init',
                **self.keys.authorization(sub='attacker', email='root@seven23.test'),
            )
        self.assertEqual(blocked.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(invalid.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(member.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(adopted.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertFalse(ShelluiIdentity.objects.filter(user=superuser).exists())

        ShelluiIdentity.objects.create(
            user=superuser,
            issuer=settings.SHELLUI_ISSUER,
            sub='root-sub',
        )
        with mock.patch('seven23.middleware.settings.MAINTENANCE', True):
            allowed = self.client.get(
                '/api/init',
                **self.keys.authorization(sub='root-sub', email='root@seven23.test'),
            )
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
