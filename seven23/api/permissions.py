"""Object permissions for ledger rows.

Owners and guests with ``W`` may write. Guests with ``R`` may read, including
opaque blobs, and may not create, update, or delete. The server cannot tell
whether a client has shared an account key out of band, so a guest who was
invited can read the ciphertext the API already stored.
"""

from django.db.models import Model
from rest_framework import permissions
from rest_framework import serializers as drf_serializers

from seven23.models.accounts.models import Account


def _authenticated(user):
    return bool(user and getattr(user, 'is_authenticated', False))


def writable_account_ids(user):
    """Account ids this user may create or modify rows in."""
    if not _authenticated(user):
        return set()
    owned = set(user.accounts.values_list('id', flat=True))
    guest = set(
        user.guests.filter(permissions='W').values_list('account_id', flat=True)
    )
    return owned | guest


def readable_account_ids(user):
    """Account ids this user may read (owned, or any guest permission)."""
    if not _authenticated(user):
        return set()
    owned = set(user.accounts.values_list('id', flat=True))
    guest = set(user.guests.values_list('account_id', flat=True))
    return owned | guest


def writable_accounts(user):
    """Queryset of accounts the user may write."""
    return Account.objects.filter(id__in=writable_account_ids(user))


def _coerce_account_id(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _posted_account_ids(data):
    rows = data if isinstance(data, list) else [data]
    found = []
    for row in rows:
        if isinstance(row, dict) and 'account' in row:
            found.append(row.get('account'))
    return found


class CanWriteAccount(permissions.BasePermission):
    """Allow reads for members and writes for owners and ``W`` guests."""

    message = 'You cannot write to this account.'

    def has_permission(self, request, view):
        if request.method != 'POST':
            return True
        allowed = writable_account_ids(request.user)
        for raw in _posted_account_ids(getattr(request, 'data', None)):
            account_id = _coerce_account_id(raw)
            if account_id is None:
                continue
            exists = Account.objects.filter(pk=account_id).exists()
            if exists and account_id not in allowed:
                return False
        return True

    def has_object_permission(self, request, view, obj):
        account_id = getattr(obj, 'account_id', None)
        if account_id is None:
            return False
        if request.method in permissions.SAFE_METHODS:
            return account_id in readable_account_ids(request.user)
        return account_id in writable_account_ids(request.user)


def restrict_ledger_fields(serializer):
    """Limit ``account`` and ``category`` to rows the caller may write."""
    request = serializer.context.get('request')
    user = getattr(request, 'user', None)
    accounts = writable_accounts(user)
    if 'account' in serializer.fields:
        serializer.fields['account'].queryset = accounts
    if 'category' in serializer.fields:
        # Imported here so permissions can load before the category app registry
        # finishes in unusual test orders. The model import is cheap.
        from seven23.models.categories.models import Category
        serializer.fields['category'].queryset = Category.objects.filter(
            account__in=accounts,
        )


def _bound_instance(serializer, attrs):
    """The row being written, including a bulk update addressed by ``id``."""
    instance = serializer.instance
    if isinstance(instance, Model):
        return instance
    object_id = attrs.get('id')
    model = getattr(getattr(serializer, 'Meta', None), 'model', None)
    if object_id in (None, '') or model is None:
        return None
    return model.objects.filter(pk=object_id).first()


def validate_ledger_target(serializer, attrs):
    """Reject a write whose account or category is outside the caller's reach."""
    request = serializer.context.get('request')
    user = getattr(request, 'user', None)
    instance = _bound_instance(serializer, attrs)
    account = attrs.get('account')
    if account is None and instance is not None:
        account = instance.account
    if account is None or account.id not in writable_account_ids(user):
        raise drf_serializers.ValidationError({
            'account': 'You cannot write to this account.',
        })
    if 'category' not in serializer.fields:
        return attrs
    if 'category' in attrs:
        category = attrs.get('category')
    elif instance is not None:
        category = instance.category
    else:
        category = None
    if category is not None and category.account_id != account.id:
        raise drf_serializers.ValidationError({
            'category': 'Category must belong to the same account.',
        })
    return attrs
