"""POST /api/v1/vault/migrate/ converts everything or nothing."""
# pylint: disable=missing-function-docstring

import hashlib

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework import status

from seven23.models.accounts.models import Account, AccountGuests
from seven23.models.categories.models import Category
from seven23.models.currency.models import Currency
from seven23.models.transactions.models import Change, DebitsCredits
from seven23.models.vault.models import VaultKeySlot
from seven23.tests.shellui_tokens import ShelluiApiTestMixin

URL = '/api/v1/vault/migrate/'
SLOT = {
    'kind': 'recovery_key',
    'label': 'Recovery key',
    'credential_id': '',
    'salt': 'c2FsdA',
    'iv': 'aXY',
    'wrapped_key': 'd3JhcA',
    'kdf_params': {'name': 'PBKDF2', 'iterations': 210000},
}


def _converted(old, **extra):
    digest = hashlib.sha256(old.encode()).hexdigest()
    return {'previous': digest, 'value': f'new-{old}', **extra}


class VaultMigrationTests(ShelluiApiTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user('v1', email='v1@seven23.test')
        self.user.profile.social_networks = 'old-social'
        self.user.profile.save()
        self.currency = Currency.objects.create(name='Euro', sign='E')
        self.account = self._account(self.user, 'old-preferences')
        self.empty = self._account(self.user, '')
        self.category = Category.objects.create(account=self.account, blob='old-category')
        self.change = Change.objects.create(account=self.account, blob='old-change')
        self.row = DebitsCredits.objects.create(account=self.account, blob='old-row')
        self.deleted = DebitsCredits.objects.create(account=self.account, blob='gone')
        self.deleted.delete()
        self.headers = self.keys.authorization(sub='v1', email='v1@seven23.test')

    def _account(self, owner, preferences):
        return Account.objects.create(
            owner=owner, name='Main', currency=self.currency, preferences=preferences,
        )

    def _body(self, **overrides):
        body = {
            'slot': SLOT,
            'accounts': [_converted('old-preferences', id=self.account.id)],
            'categories': [_converted('old-category', id=self.category.id)],
            'changes': [_converted('old-change', id=self.change.id)],
            'debitscredits': [_converted('old-row', id=self.row.id)],
            'social_networks': _converted('old-social'),
        }
        body.update(overrides)
        return body

    def _post(self, body):
        return self.client.post(URL, body, format='json', **self.headers)

    def _values(self):
        for item in (self.account, self.category, self.change, self.row, self.user.profile):
            item.refresh_from_db()
        return [
            self.account.preferences,
            self.category.blob,
            self.change.blob,
            self.row.blob,
            self.user.profile.social_networks,
        ]

    def _assert_untouched(self, response, code):
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data['code'], code)
        self.assertTrue(all(value.startswith('old-') for value in self._values()))

    def test_everything_is_converted_with_the_first_slot(self):
        edited = self.row.last_edited
        response = self._post(self._body())
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data['has_vault'])
        self.assertEqual(len(response.data['key_slots']), 1)
        self.assertTrue(all(value.startswith('new-old-') for value in self._values()))
        self.assertGreater(self.row.last_edited, edited)
        self.deleted.refresh_from_db()
        self.assertEqual(self.deleted.blob, '')

    def test_a_row_the_client_did_not_read_stops_the_migration(self):
        DebitsCredits.objects.create(account=self.account, blob='old-late')
        self._assert_untouched(self._post(self._body()), 'data_changed')
        self.assertFalse(VaultKeySlot.objects.filter(user=self.user).exists())

    def test_a_value_edited_meanwhile_stops_the_migration(self):
        self.user.profile.social_networks = 'old-social-edited'
        self.user.profile.save()
        self._assert_untouched(self._post(self._body()), 'data_changed')
        self.assertFalse(VaultKeySlot.objects.filter(user=self.user).exists())

    def test_profile_data_cannot_be_forgotten(self):
        body = self._body()
        del body['social_networks']
        self._assert_untouched(self._post(body), 'data_changed')

    def test_a_missing_list_is_refused(self):
        body = self._body()
        del body['debitscredits']
        self.assertEqual(self._post(body).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(VaultKeySlot.objects.filter(user=self.user).exists())

    def test_a_plaintext_key_is_refused(self):
        response = self._post(self._body(slot={**SLOT, 'cipher': 'secret'}))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_a_second_migration_is_refused(self):
        VaultKeySlot.objects.create(
            user=self.user, kind='passphrase', label='x', salt='s', iv='i', wrapped_key='w',
        )
        self._assert_untouched(self._post(self._body()), 'vault_exists')

    def test_rows_of_other_owners_are_out_of_reach(self):
        other = User.objects.create_user('other', email='other@seven23.test')
        shared = self._account(other, 'old-shared')
        AccountGuests.objects.create(account=shared, user=self.user, permissions='W')
        foreign = DebitsCredits.objects.create(account=shared, blob='old-foreign')
        body = self._body()
        body['debitscredits'].append(_converted('old-foreign', id=foreign.id))
        self._assert_untouched(self._post(body), 'data_changed')
        self.assertEqual(self._post(self._body()).status_code, status.HTTP_201_CREATED)
        foreign.refresh_from_db()
        self.assertEqual(foreign.blob, 'old-foreign')

    def test_a_body_over_the_django_form_limit_is_accepted(self):
        for index in range(600):
            DebitsCredits.objects.create(
                account=self.account, blob=f'old-{index}-' + 'x' * 5000,
            )
        converted = [
            _converted(row.blob, id=row.id)
            for row in DebitsCredits.objects.filter(account=self.account, deleted=False)
        ]
        response = self._post(self._body(debitscredits=converted))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_sign_in_is_required(self):
        response = self.client.post(URL, self._body(), format='json')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
