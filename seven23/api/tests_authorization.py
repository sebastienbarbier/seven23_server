"""Cross-account writes and read-only guests."""
# pylint: disable=missing-function-docstring

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from seven23.models.accounts.models import Account, AccountGuests
from seven23.models.categories.models import Category
from seven23.models.currency.models import Currency
from seven23.models.transactions.models import Change, DebitsCredits


class LedgerAuthorizationTests(TestCase):
    """A caller can write only the accounts they own or guest-write."""

    def setUp(self):
        self.client = APIClient()
        self.usd = Currency.objects.create(name='US Dollars', sign='USD', code='USD')
        self.owner = User.objects.create_user('owner', 'owner@seven23.test')
        self.attacker = User.objects.create_user('attacker', 'attacker@seven23.test')
        self.reader = User.objects.create_user('reader', 'reader@seven23.test')
        self.writer = User.objects.create_user('writer', 'writer@seven23.test')
        self.account = Account.objects.create(
            owner=self.owner,
            name='Household',
            currency=self.usd,
        )
        self.other = Account.objects.create(
            owner=self.attacker,
            name='Attacker',
            currency=self.usd,
        )
        self.category = Category.objects.create(account=self.account, blob='food')
        self.other_category = Category.objects.create(account=self.other, blob='rent')
        self.row = DebitsCredits.objects.create(
            account=self.account,
            category=self.category,
            blob='spent',
        )
        self.change = Change.objects.create(account=self.account, blob='fx')
        AccountGuests.objects.create(
            account=self.account,
            user=self.reader,
            permissions='R',
        )
        AccountGuests.objects.create(
            account=self.account,
            user=self.writer,
            permissions='W',
        )

    def test_cross_account_creates_are_forbidden(self):
        self.client.force_authenticate(user=self.attacker)
        before_categories = Category.objects.filter(account=self.account).count()
        before_changes = Change.objects.filter(account=self.account).count()
        before_rows = DebitsCredits.objects.filter(account=self.account).count()

        category = self.client.post(
            '/api/v1/categories',
            {'account': self.account.id, 'blob': 'injected'},
            format='json',
        )
        change = self.client.post(
            '/api/v1/changes',
            {'account': self.account.id, 'blob': 'injected'},
            format='json',
        )
        debit = self.client.post(
            '/api/v1/debitscredits',
            {'account': self.account.id, 'blob': 'injected'},
            format='json',
        )
        mixed = self.client.post(
            '/api/v1/debitscredits',
            [
                {'account': self.other.id, 'blob': 'own'},
                {'account': self.account.id, 'blob': 'theirs'},
            ],
            format='json',
        )

        self.assertEqual(category.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(change.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(debit.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(mixed.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Category.objects.filter(account=self.account).count(), before_categories)
        self.assertEqual(Change.objects.filter(account=self.account).count(), before_changes)
        self.assertEqual(DebitsCredits.objects.filter(account=self.account).count(), before_rows)
        self.assertFalse(DebitsCredits.objects.filter(blob='own').exists())

    def test_update_cannot_move_a_row_onto_another_account(self):
        own = DebitsCredits.objects.create(account=self.other, blob='mine')
        own_change = Change.objects.create(account=self.other, blob='mine-fx')
        self.client.force_authenticate(user=self.attacker)

        moved = self.client.put(
            f'/api/v1/debitscredits/{own.id}',
            {
                'account': self.account.id,
                'blob': 'mine',
                'active': True,
                'deleted': False,
            },
            format='json',
        )
        moved_change = self.client.patch(
            f'/api/v1/changes/{own_change.id}',
            {'account': self.account.id},
            format='json',
        )
        self.assertEqual(moved.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(moved_change.status_code, status.HTTP_400_BAD_REQUEST)
        own.refresh_from_db()
        own_change.refresh_from_db()
        self.assertEqual(own.account_id, self.other.id)
        self.assertEqual(own_change.account_id, self.other.id)

    def test_category_must_belong_to_the_target_account(self):
        self.client.force_authenticate(user=self.owner)
        foreign = self.client.post(
            '/api/v1/debitscredits',
            {
                'account': self.account.id,
                'category': self.other_category.id,
                'blob': 'linked',
            },
            format='json',
        )
        missing = self.client.post(
            '/api/v1/categories',
            {'blob': 'orphan'},
            format='json',
        )
        unknown = self.client.post(
            '/api/v1/changes',
            {'account': 999999, 'blob': 'nope'},
            format='json',
        )
        self.assertEqual(foreign.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(unknown.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Category.objects.filter(blob='orphan').exists())
        self.assertFalse(DebitsCredits.objects.filter(blob='linked').exists())

    def test_read_only_guest_can_read_and_cannot_write(self):
        self.client.force_authenticate(user=self.reader)
        listed = self.client.get('/api/v1/debitscredits')
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertTrue(any(item['blob'] == 'spent' for item in listed.json()))
        categories = self.client.get('/api/v1/categories')
        self.assertEqual(categories.status_code, status.HTTP_200_OK)
        self.assertTrue(any(item['blob'] == 'food' for item in categories.json()))

        posted = self.client.post(
            '/api/v1/debitscredits',
            {'account': self.account.id, 'blob': 'guest-write'},
            format='json',
        )
        patched = self.client.patch(
            f'/api/v1/debitscredits/{self.row.id}',
            {'blob': 'hacked'},
            format='json',
        )
        deleted = self.client.delete(f'/api/v1/debitscredits/{self.row.id}')
        bulk = self.client.delete(
            '/api/v1/categories',
            [self.category.id],
            format='json',
        )
        self.assertEqual(posted.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(patched.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(deleted.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(bulk.status_code, status.HTTP_403_FORBIDDEN)
        self.row.refresh_from_db()
        self.category.refresh_from_db()
        self.assertEqual(self.row.blob, 'spent')
        self.assertEqual(self.category.blob, 'food')
        self.assertFalse(DebitsCredits.objects.filter(blob='guest-write').exists())

    def test_write_guest_can_create(self):
        self.client.force_authenticate(user=self.writer)
        created = self.client.post(
            '/api/v1/categories',
            {'account': self.account.id, 'blob': 'shared'},
            format='json',
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.assertEqual(created.json()['account'], self.account.id)
        updated = self.client.patch(
            f'/api/v1/changes/{self.change.id}',
            {'blob': 'guest-edit'},
            format='json',
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.change.refresh_from_db()
        self.assertEqual(self.change.blob, 'guest-edit')
