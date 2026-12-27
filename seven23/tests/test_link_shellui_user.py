"""The operator command that links a Shellui subject to an existing user."""
# Test names describe the case. Method docstrings would repeat them.
# pylint: disable=missing-function-docstring

from io import StringIO

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase

from seven23.models.accounts.models import Account
from seven23.models.currency.models import Currency
from seven23.models.identity.linking import resolve_user
from seven23.models.identity.models import ShelluiIdentity

User = get_user_model()


class LinkShelluiUserTests(TestCase):
    """Staff accounts are linked by an operator, never by email."""

    def setUp(self):
        self.boss = User.objects.create_superuser('boss', 'boss@seven23.test', 'operator-pass')

    def link(self, sub='5', username='boss'):
        out = StringIO()
        call_command('link_shellui_user', username, sub=sub, stdout=out)
        return out.getvalue()

    def sign_in(self, sub='5'):
        return resolve_user(settings.SHELLUI_ISSUER, sub, 'boss@seven23.test', email_verified=True)

    def test_links_before_the_first_sign_in(self):
        self.link()
        self.assertEqual(self.sign_in(), self.boss)
        self.assertIn('Already linked', self.link())

    def test_moves_the_link_from_an_empty_account(self):
        self.assertNotEqual(self.sign_in(), self.boss)
        self.link()
        self.assertEqual(self.sign_in(), self.boss)

    def test_keeps_an_account_that_holds_data(self):
        other = self.sign_in()
        currency = Currency.objects.create(name='Euro', sign='EUR')
        Account.objects.create(owner=other, name='Main', currency=currency)
        with self.assertRaises(CommandError):
            self.link()
        self.assertEqual(ShelluiIdentity.objects.get().user, other)

    def test_refuses_bad_input(self):
        self.link()
        for options in ({'sub': '6'}, {'sub': ' '}, {'username': 'nobody'}):
            with self.assertRaises(CommandError):
                self.link(**options)
