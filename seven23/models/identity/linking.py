"""Find or create the Django user for a Shellui access token.

v1 migration links ``(issuer, sub)`` to an existing local user only when
``email_verified`` is exactly true and exactly one unlinked, non-staff user
has that email. When several do, the only one that owns accounts is linked.
Staff and superusers are never adopted: operators stay on ``createsuperuser``
and the ``link_shellui_user`` command. A missing or false verification
claim creates a new user and leaves existing rows alone, unless an unlinked
user with that email owns accounts. Sign-in is then refused: a new empty user
would look like lost data.

The candidate rows are locked with ``select_for_update`` when the database
supports it. A one-to-one collision raises ``LinkConflict`` instead of
attaching the subject to whichever row happened to win.
"""

import re

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction

from seven23.models.accounts.models import Account
from seven23.models.identity.models import ShelluiIdentity


class AmbiguousEmailLink(Exception):
    """Several unlinked local users have this email, and none is the clear owner."""

    def __init__(self, email):
        super().__init__(email)
        self.email = email


class UnverifiedEmailLink(Exception):
    """An unlinked user with this email owns accounts, but the email is not proven."""


class LinkConflict(Exception):
    """Another subject already owns the candidate user."""

    def __init__(self, issuer, sub):
        super().__init__(issuer, sub)
        self.issuer = issuer
        self.sub = sub


_USERNAME_SAFE = re.compile(r'[^\w.@+-]+')


def subject_to_text(sub):
    """Canonical text form of a JWT ``sub`` claim."""
    if isinstance(sub, bool) or sub is None:
        return ''
    if isinstance(sub, int):
        return str(sub)
    if isinstance(sub, str):
        return sub.strip()
    return ''


def _unique_username(email, sub):
    if isinstance(email, str) and '@' in email:
        local = email.split('@', 1)[0]
    else:
        local = 'user'
    local = _USERNAME_SAFE.sub('', local).strip('.-') or 'user'
    local = local[:140]
    candidate = local
    suffix = 0
    user_model = get_user_model()
    while user_model.objects.filter(username__iexact=candidate).exists():
        suffix += 1
        extra = f'-{suffix}'
        candidate = f'{local[:150 - len(extra)]}{extra}'
    if not candidate:
        candidate = f'user-{sub}'[:150]
    return candidate


def _normalize_email(email):
    if not isinstance(email, str):
        return ''
    return email.strip()[:254]


def _lock(queryset):
    """Row-lock ``queryset`` on databases that support ``FOR UPDATE``."""
    if connection.features.has_select_for_update:
        return queryset.select_for_update()
    return queryset


def _sync_email(user, email):
    """Copy a verified address onto ``user`` when nobody else already has it."""
    if not email:
        return
    user_model = get_user_model()
    taken = user_model.objects.filter(email__iexact=email).exclude(pk=user.pk).exists()
    if taken:
        return
    if user.email != email:
        user.email = email
        user.save(update_fields=['email'])


def _adoptable_matches(email):
    """Unlinked users who are not operators and share ``email``.

    Staff and superusers are excluded so a token can never become the operator
    by email equality. The user rows are locked for the rest of the transaction.
    """
    user_model = get_user_model()
    linked_ids = ShelluiIdentity.objects.values('user_id')
    queryset = (
        user_model.objects
        .filter(email__iexact=email, is_staff=False, is_superuser=False)
        .exclude(pk__in=linked_ids)
        .order_by('id')
    )
    return list(_lock(queryset))


def _single_owner(matches):
    """Narrow several matches to the only one that owns accounts, if there is one.

    v1 allowed two registrations with one address, often an abandoned empty one.
    """
    if len(matches) < 2:
        return matches
    owners = set(
        Account.objects.filter(owner__in=matches).values_list('owner_id', flat=True)
    )
    if len(owners) != 1:
        return matches
    return [user for user in matches if user.pk in owners]


def _link_or_create(issuer, sub, email, email_verified):
    user_model = get_user_model()
    existing = (
        ShelluiIdentity.objects
        .select_related('user')
        .filter(issuer=issuer, sub=sub)
        .first()
    )
    if existing is not None:
        if email_verified:
            _sync_email(existing.user, email)
        return existing.user

    if email and email_verified:
        matches = _single_owner(_adoptable_matches(email))
        if len(matches) > 1:
            raise AmbiguousEmailLink(email)
        if len(matches) == 1:
            user = matches[0]
            ShelluiIdentity.objects.create(user=user, issuer=issuer, sub=sub)
            _sync_email(user, email)
            return user

    if email and not email_verified:
        matches = _adoptable_matches(email)
        if Account.objects.filter(owner__in=matches).exists():
            raise UnverifiedEmailLink()

    user = user_model.objects.create_user(
        username=_unique_username(email, sub),
        email=email,
    )
    ShelluiIdentity.objects.create(user=user, issuer=issuer, sub=sub)
    return user


def user_after_integrity_error(issuer, sub, email, email_verified):
    """Return the winner of a same-subject race, or raise ``LinkConflict``.

    A one-to-one collision means another subject already owns the candidate.
    Falling through to a different user would adopt the wrong account.
    """
    existing = (
        ShelluiIdentity.objects
        .select_related('user')
        .filter(issuer=issuer, sub=sub)
        .first()
    )
    if existing is None:
        raise LinkConflict(issuer, sub)
    if email_verified:
        _sync_email(existing.user, email)
    return existing.user


def resolve_user(issuer, sub, email, email_verified=False):
    """Return the local user for this subject, creating the link if needed.

    ``email_verified`` must be the boolean ``True``. Any other value skips
    adoption of an existing user. Raises ``AmbiguousEmailLink`` when several
    adoptable users share ``email`` and not exactly one of them owns accounts.
    Raises ``UnverifiedEmailLink`` when an unverified ``email`` belongs to an
    unlinked user who owns accounts. Raises ``LinkConflict`` when a concurrent
    one-to-one insert loses. A concurrent first sign-in that loses the unique
    ``(issuer, sub)`` race returns the user the winner linked.
    """
    sub_text = subject_to_text(sub)
    if not issuer or not sub_text:
        raise ValueError('issuer and sub are required')
    email_text = _normalize_email(email)
    verified = email_verified is True
    try:
        with transaction.atomic():
            return _link_or_create(issuer, sub_text, email_text, verified)
    except IntegrityError:
        return user_after_integrity_error(issuer, sub_text, email_text, verified)
