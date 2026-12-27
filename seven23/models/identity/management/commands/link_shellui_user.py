"""Link a Shellui subject to an existing Seven23 user.

Sign-in never adopts staff, superusers, or an account whose email does not
match. This is the out-of-band link for those cases.
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from seven23.models.accounts.models import Account
from seven23.models.identity.linking import subject_to_text
from seven23.models.identity.models import ShelluiIdentity


class Command(BaseCommand):
    """``manage.py link_shellui_user <username> --sub <subject>``"""

    help = (
        'Link a Shellui subject to an existing user. If that subject already signed in and '
        'got a new account, the link moves, unless the new account holds data.'
    )

    def add_arguments(self, parser):
        parser.add_argument('username', help='Existing Seven23 user that owns the data.')
        parser.add_argument('--sub', required=True, help='Shellui user id (JWT sub claim).')
        parser.add_argument('--issuer', default=settings.SHELLUI_ISSUER)

    @transaction.atomic
    def handle(self, *args, **options):
        sub = subject_to_text(options['sub'])
        if not sub:
            raise CommandError('--sub is empty.')
        try:
            user = get_user_model().objects.get(username=options['username'])
        except get_user_model().DoesNotExist as exc:
            raise CommandError('No user has that username.') from exc

        link = ShelluiIdentity.objects.filter(issuer=options['issuer'], sub=sub).first()
        if link is not None and link.user_id == user.pk:
            self.stdout.write('Already linked.')
            return
        if ShelluiIdentity.objects.filter(user=user).exists():
            raise CommandError('That user is already linked to another Shellui subject.')
        if link is None:
            ShelluiIdentity.objects.create(user=user, issuer=options['issuer'], sub=sub)
            self.stdout.write(f'Linked user {user.pk}.')
            return
        if Account.objects.filter(owner_id=link.user_id).exists():
            raise CommandError(
                f'User {link.user_id} already uses that subject and has accounts. Nothing was changed.'
            )
        previous = link.user_id
        link.user = user
        link.save(update_fields=['user'])
        self.stdout.write(f'Moved the link from empty user {previous} to user {user.pk}.')
