"""Wrapped vault key slots.

The server stores only client-wrapped key material (salt, iv, wrapped_key,
kdf parameters). It never accepts or persists a plaintext encryption key.
There is intentionally no ``cipher`` field.
"""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class VaultKeySlot(models.Model):
    """One way for a user to unwrap their vault key."""

    # A user needs a handful of factors (passkey, passphrase, recovery), not a
    # place to store arbitrary blobs. Lengths cover base64 wrapped keys and
    # WebAuthn credential ids without accepting multi-megabyte rows.
    MAX_SLOTS_PER_USER = 8
    MAX_CREDENTIAL_ID_LENGTH = 512
    MAX_SALT_LENGTH = 256
    MAX_IV_LENGTH = 128
    MAX_WRAPPED_KEY_LENGTH = 4096
    MAX_KDF_PARAMS_BYTES = 4096

    KIND_PASSKEY_PRF = 'passkey_prf'
    KIND_PASSPHRASE = 'passphrase'
    KIND_RECOVERY_KEY = 'recovery_key'
    KIND_CHOICES = (
        (KIND_PASSKEY_PRF, _('Passkey PRF')),
        (KIND_PASSPHRASE, _('Passphrase')),
        (KIND_RECOVERY_KEY, _('Recovery key')),
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='vault_key_slots',
    )
    kind = models.CharField(_('Kind'), max_length=32, choices=KIND_CHOICES)
    label = models.CharField(_('Label'), max_length=255)
    credential_id = models.CharField(
        _('Credential id'),
        max_length=512,
        blank=True,
        null=True,
    )
    salt = models.CharField(_('Salt'), max_length=256)
    iv = models.CharField(_('IV'), max_length=128)
    wrapped_key = models.CharField(_('Wrapped key'), max_length=4096)
    kdf_params = models.JSONField(_('KDF parameters'), blank=True, null=True)
    created_at = models.DateTimeField(_('Created at'), auto_now_add=True)

    class Meta:
        verbose_name = _('Vault key slot')
        verbose_name_plural = _('Vault key slots')
        ordering = ('created_at', 'id')

    def __str__(self):
        return f'{self.user_id} {self.kind} {self.label}'
