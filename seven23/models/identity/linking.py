"""Find or create the Django user for a verified Shellui access token.

v1 migration: a first sign-in links ``(issuer, sub)`` to an existing local
user when exactly one unlinked user has the same email, case-insensitively.
Several unlinked users with that email are left untouched. Linking one of
them would be a silent cross-account takeover, so authentication fails
instead of creating another user or guessing.
"""

import re

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction

from seven23.models.identity.models import ShelluiIdentity


class AmbiguousEmailLink(Exception):
    """More than one unlinked local user has this email."""

    def __init__(self, email):
        super().__init__(email)
        self.email = email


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


def _sync_email(user, email):
    if email and user.email != email:
        user.email = email
        user.save(update_fields=['email'])


def _link_or_create(issuer, sub, email):
    user_model = get_user_model()
    existing = (
        ShelluiIdentity.objects
        .select_related('user')
        .filter(issuer=issuer, sub=sub)
        .first()
    )
    if existing is not None:
        _sync_email(existing.user, email)
        return existing.user

    if email:
        matches = list(
            user_model.objects
            .filter(email__iexact=email, shellui_identity__isnull=True)
            .order_by('id')
        )
        if len(matches) > 1:
            raise AmbiguousEmailLink(email)
        if len(matches) == 1:
            user = matches[0]
            ShelluiIdentity.objects.create(user=user, issuer=issuer, sub=sub)
            _sync_email(user, email)
            return user

    user = user_model.objects.create_user(
        username=_unique_username(email, sub),
        email=email,
    )
    ShelluiIdentity.objects.create(user=user, issuer=issuer, sub=sub)
    return user


def resolve_user(issuer, sub, email):
    """Return the local user for this subject, creating the link if needed.

    Raises ``AmbiguousEmailLink`` when several unlinked users share ``email``.
    A concurrent first sign-in that loses the unique ``(issuer, sub)`` race
    returns the user the winner linked.
    """
    sub_text = subject_to_text(sub)
    if not issuer or not sub_text:
        raise ValueError('issuer and sub are required')
    email_text = _normalize_email(email)
    try:
        with transaction.atomic():
            return _link_or_create(issuer, sub_text, email_text)
    except IntegrityError:
        existing = (
            ShelluiIdentity.objects
            .select_related('user')
            .filter(issuer=issuer, sub=sub_text)
            .first()
        )
        if existing is None:
            raise
        _sync_email(existing.user, email_text)
        return existing.user
