"""All-or-nothing conversion of a v1 user's data to a vault key.

The client decrypts everything with the old password-derived key, encrypts it
with a new random key, and posts the result with the wrapped new key. The key
slot and every converted value are written in one transaction, so a failure
leaves the old data and the old key untouched.

Each value carries the SHA-256 of the ciphertext it replaces. The request is
refused when a value changed, appeared, or disappeared since the client read
it: storing the new key next to a value the client never saw would leave that
value locked with a key nobody keeps.
"""

import hashlib

from django.utils import timezone
from rest_framework import serializers

from seven23.api.vault.serializers import VaultKeySlotSerializer
from seven23.models.accounts.models import Account
from seven23.models.categories.models import Category
from seven23.models.transactions.models import Change, DebitsCredits

BATCH_SIZE = 500


class DataChanged(Exception):
    """The stored data is not the data the client converted."""


class ConvertedValueSerializer(serializers.Serializer):  # pylint: disable=abstract-method
    """New ciphertext, and the hash of the ciphertext it replaces."""

    previous = serializers.RegexField(r'^[0-9a-f]{64}$')
    value = serializers.CharField(allow_blank=False, trim_whitespace=False)


class ConvertedRowSerializer(ConvertedValueSerializer):  # pylint: disable=abstract-method
    """A converted value that belongs to one row."""

    id = serializers.IntegerField()


class VaultMigrationSerializer(serializers.Serializer):  # pylint: disable=abstract-method
    """Everything the user owns that is encrypted, plus the first key slot.

    The four lists are required so a client that failed to read one of them
    cannot pass it off as empty by leaving it out.
    """

    slot = VaultKeySlotSerializer()
    accounts = ConvertedRowSerializer(many=True)
    categories = ConvertedRowSerializer(many=True)
    changes = ConvertedRowSerializer(many=True)
    debitscredits = ConvertedRowSerializer(many=True)
    social_networks = ConvertedValueSerializer(required=False, allow_null=True)

    def validate_slot(self, value):
        """The nested serializer has no ``initial_data``, so repeat its check."""
        raw = self.initial_data.get('slot')
        if isinstance(raw, dict) and 'cipher' in raw:
            raise serializers.ValidationError('Plaintext encryption keys are not accepted.')
        return value


def _digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def _replace(queryset, field, converted):
    """Swap ``field`` on exactly the rows that hold a value, or raise."""
    rows = {row.pk: row for row in queryset if getattr(row, field)}
    posted = {item['id']: item for item in converted}
    if len(posted) != len(converted) or posted.keys() != rows.keys():
        raise DataChanged()
    now = timezone.now()
    fields = [field]
    if hasattr(queryset.model, 'last_edited'):
        # bulk_update skips auto_now. Other devices sync on this date.
        fields.append('last_edited')
    for pk, row in rows.items():
        if _digest(getattr(row, field)) != posted[pk]['previous']:
            raise DataChanged()
        setattr(row, field, posted[pk]['value'])
        if 'last_edited' in fields:
            row.last_edited = now
    queryset.model.objects.bulk_update(rows.values(), fields, batch_size=BATCH_SIZE)


def _replace_social_networks(profile, converted):
    current = profile.social_networks or ''
    if bool(current) != bool(converted):
        raise DataChanged()
    if not current:
        return
    if _digest(current) != converted['previous']:
        raise DataChanged()
    profile.social_networks = converted['value']
    profile.save(update_fields=['social_networks'])


def convert_user_data(user, data, lock):
    """Write the converted values. Call inside a transaction.

    Only accounts the user owns are included. Rows in an account shared by
    somebody else are encrypted with that person's key. ``lock`` adds a row
    lock where the database supports it.
    """
    _replace(lock(Account.objects.filter(owner=user)), 'preferences', data['accounts'])
    for model, name in (
        (Category, 'categories'),
        (Change, 'changes'),
        (DebitsCredits, 'debitscredits'),
    ):
        rows = model.objects.filter(account__owner=user, deleted=False)
        _replace(lock(rows), 'blob', data[name])
    _replace_social_networks(user.profile, data.get('social_networks'))
