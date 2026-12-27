"""Wrapped vault key slots: create, read, delete, and per-user isolation."""
# pylint: disable=missing-function-docstring

import time
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework import status

from seven23.models.vault.models import VaultKeySlot
from seven23.tests.contracts.shapes import assert_json_shape
from seven23.tests.contracts.v2.schemas import USER_V2, VAULT_V2
from seven23.tests.shellui_tokens import ShelluiApiTestMixin

User = get_user_model()


def _slot(**overrides):
    body = {
        'kind': 'passphrase',
        'label': 'Laptop passphrase',
        'salt': 'c2FsdA',
        'iv': 'aXY',
        'wrapped_key': 'd3JhcHBlZC1rZXk',
        'kdf_params': {'name': 'PBKDF2', 'iterations': 600000},
    }
    body.update(overrides)
    return body


class VaultApiTests(ShelluiApiTestMixin, TestCase):
    """Create, list and delete wrapped key slots for the signed-in user."""

    def setUp(self):
        super().setUp()
        self.alice = self.keys.authorization(sub='alice', email='alice@seven23.test')
        self.bob = self.keys.authorization(sub='bob', email='bob@seven23.test')

    def test_model_has_no_plaintext_cipher_field(self):
        names = {field.name for field in VaultKeySlot._meta.get_fields()}
        self.assertNotIn('cipher', names)

    def test_unauthenticated_vault_is_rejected(self):
        response = self.client.get('/api/v1/vault/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_create_list_and_profile_flag(self):
        created = self.client.post('/api/v1/vault/slots/', _slot(), format='json', **self.alice)
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        listed = self.client.get('/api/v1/vault/', **self.alice)
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        data = listed.json()
        assert_json_shape(data, VAULT_V2)
        self.assertIs(data['has_vault'], True)
        self.assertEqual(data['version'], 1)
        self.assertEqual(len(data['key_slots']), 1)
        slot = data['key_slots'][0]
        self.assertEqual(slot['kind'], 'passphrase')
        self.assertEqual(slot['wrapped_key'], 'd3JhcHBlZC1rZXk')
        self.assertEqual(slot['kdf_params']['iterations'], 600000)
        self.assertIsNone(slot['credential_id'])
        profile = self.client.get('/api/v1/user/', **self.alice)
        assert_json_shape(profile.json(), USER_V2)
        self.assertIs(profile.json()['has_vault'], True)

    def test_accepts_each_kind(self):
        passkey = self.client.post(
            '/api/v1/vault/slots/',
            _slot(kind='passkey_prf', label='Touch ID', credential_id='cred-1', kdf_params=None),
            format='json',
            **self.alice,
        )
        recovery = self.client.post(
            '/api/v1/vault/slots/',
            _slot(kind='recovery_key', label='Paper card'),
            format='json',
            **self.alice,
        )
        self.assertEqual(passkey.status_code, status.HTTP_201_CREATED)
        self.assertEqual(passkey.json()['credential_id'], 'cred-1')
        self.assertIsNone(passkey.json()['kdf_params'])
        self.assertEqual(recovery.status_code, status.HTTP_201_CREATED)
        self.assertEqual(recovery.json()['kind'], 'recovery_key')

    def test_rejects_invalid_payloads_and_plaintext_cipher(self):
        invalid_kind = self.client.post(
            '/api/v1/vault/slots/',
            _slot(kind='password'),
            format='json',
            **self.alice,
        )
        self.assertEqual(invalid_kind.status_code, status.HTTP_400_BAD_REQUEST)

        missing = self.client.post(
            '/api/v1/vault/slots/',
            {'kind': 'passphrase', 'label': 'No key'},
            format='json',
            **self.alice,
        )
        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)

        kdf_list = self.client.post(
            '/api/v1/vault/slots/',
            _slot(kdf_params=['PBKDF2']),
            format='json',
            **self.alice,
        )
        self.assertEqual(kdf_list.status_code, status.HTTP_400_BAD_REQUEST)

        plaintext = 'super-secret-plaintext-key'
        cipher = self.client.post(
            '/api/v1/vault/slots/',
            _slot(cipher=plaintext),
            format='json',
            **self.alice,
        )
        self.assertEqual(cipher.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertNotIn(plaintext, cipher.content.decode())
        self.assertEqual(VaultKeySlot.objects.count(), 0)

        not_object = self.client.post(
            '/api/v1/vault/slots/',
            [_slot()],
            format='json',
            **self.alice,
        )
        self.assertEqual(not_object.status_code, status.HTTP_400_BAD_REQUEST)

    def test_last_slot_cannot_be_deleted(self):
        first = self.client.post(
            '/api/v1/vault/slots/',
            _slot(label='First'),
            format='json',
            **self.alice,
        ).json()
        lone = self.client.delete(f"/api/v1/vault/slots/{first['id']}/", **self.alice)
        self.assertEqual(lone.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(VaultKeySlot.objects.filter(id=first['id']).exists())

        second = self.client.post(
            '/api/v1/vault/slots/',
            _slot(label='Second', kind='recovery_key'),
            format='json',
            **self.alice,
        ).json()
        removed = self.client.delete(f"/api/v1/vault/slots/{first['id']}/", **self.alice)
        self.assertEqual(removed.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(removed.content, b'')
        self.assertFalse(VaultKeySlot.objects.filter(id=first['id']).exists())
        self.assertTrue(VaultKeySlot.objects.filter(id=second['id']).exists())

        last = self.client.delete(f"/api/v1/vault/slots/{second['id']}/", **self.alice)
        self.assertEqual(last.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(VaultKeySlot.objects.filter(id=second['id']).exists())

    def test_slots_are_isolated_per_user(self):
        created = self.client.post(
            '/api/v1/vault/slots/',
            _slot(label='Alice only'),
            format='json',
            **self.alice,
        )
        slot_id = created.json()['id']
        bob_list = self.client.get('/api/v1/vault/', **self.bob)
        self.assertEqual(bob_list.status_code, status.HTTP_200_OK)
        self.assertEqual(bob_list.json()['key_slots'], [])
        self.assertIs(bob_list.json()['has_vault'], False)

        stolen = self.client.delete(f'/api/v1/vault/slots/{slot_id}/', **self.bob)
        self.assertEqual(stolen.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(VaultKeySlot.objects.filter(id=slot_id).exists())
        alice = User.objects.get(email='alice@seven23.test')
        self.assertEqual(VaultKeySlot.objects.get(id=slot_id).user_id, alice.id)

    def test_field_and_count_limits(self):
        oversized = self.client.post(
            '/api/v1/vault/slots/',
            _slot(salt='s' * 257),
            format='json',
            **self.alice,
        )
        self.assertEqual(oversized.status_code, status.HTTP_400_BAD_REQUEST)
        wrapped = self.client.post(
            '/api/v1/vault/slots/',
            _slot(wrapped_key='k' * 4097),
            format='json',
            **self.alice,
        )
        self.assertEqual(wrapped.status_code, status.HTTP_400_BAD_REQUEST)
        deep = {'a': {'b': {'c': {'d': {'e': 'too-deep'}}}}}
        kdf = self.client.post(
            '/api/v1/vault/slots/',
            _slot(kdf_params=deep),
            format='json',
            **self.alice,
        )
        self.assertEqual(kdf.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(VaultKeySlot.objects.count(), 0)

        for index in range(VaultKeySlot.MAX_SLOTS_PER_USER):
            created = self.client.post(
                '/api/v1/vault/slots/',
                _slot(label=f'Slot {index}'),
                format='json',
                **self.alice,
            )
            self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.content)
        extra = self.client.post(
            '/api/v1/vault/slots/',
            _slot(label='One too many'),
            format='json',
            **self.alice,
        )
        self.assertEqual(extra.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            VaultKeySlot.objects.filter(user__email='alice@seven23.test').count(),
            VaultKeySlot.MAX_SLOTS_PER_USER,
        )

    def test_recovery_and_penultimate_delete_require_step_up(self):
        first = self.client.post(
            '/api/v1/vault/slots/',
            _slot(label='Daily', kind='passphrase'),
            format='json',
            **self.alice,
        ).json()
        second = self.client.post(
            '/api/v1/vault/slots/',
            _slot(label='Paper', kind='recovery_key'),
            format='json',
            **self.alice,
        ).json()
        third = self.client.post(
            '/api/v1/vault/slots/',
            _slot(label='Phone', kind='passkey_prf', credential_id='cred'),
            format='json',
            **self.alice,
        ).json()
        stale = self.keys.authorization(
            sub='alice',
            email='alice@seven23.test',
            auth_time=int(time.time()) - 600,
        )
        recovery = self.client.delete(
            f"/api/v1/vault/slots/{second['id']}/",
            **stale,
        )
        self.assertEqual(recovery.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(VaultKeySlot.objects.filter(id=second['id']).exists())

        removed = self.client.delete(
            f"/api/v1/vault/slots/{third['id']}/",
            **stale,
        )
        self.assertEqual(removed.status_code, status.HTTP_204_NO_CONTENT)

        penultimate = self.client.delete(
            f"/api/v1/vault/slots/{first['id']}/",
            **stale,
        )
        self.assertEqual(penultimate.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(VaultKeySlot.objects.count(), 2)

        fresh = self.client.delete(
            f"/api/v1/vault/slots/{first['id']}/",
            **self.alice,
        )
        self.assertEqual(fresh.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(VaultKeySlot.objects.count(), 1)

    def test_delete_takes_a_row_lock_when_supported(self):
        first = self.client.post(
            '/api/v1/vault/slots/',
            _slot(label='One'),
            format='json',
            **self.alice,
        ).json()
        self.client.post(
            '/api/v1/vault/slots/',
            _slot(label='Two', kind='passphrase'),
            format='json',
            **self.alice,
        )
        called = {}

        def spy(queryset, *args, **kwargs):  # pylint: disable=unused-argument
            called['yes'] = True
            return queryset

        with mock.patch(
            'seven23.api.vault.views.connection.features.has_select_for_update',
            True,
        ), mock.patch('django.db.models.query.QuerySet.select_for_update', spy):
            response = self.client.delete(
                f"/api/v1/vault/slots/{first['id']}/",
                **self.alice,
            )
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertTrue(called.get('yes'))
