"""Link a Django user to a stable Shellui Identity subject."""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class ShelluiIdentity(models.Model):
    """One Shellui ``(issuer, sub)`` pair belongs to one local user.

    ``sub`` is stored as text. Identity-service sends it as a string, and an
    integer claim is coerced to a string before lookup so ``8`` and ``"8"``
    cannot create two links.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='shellui_identity',
    )
    issuer = models.CharField(_('Issuer'), max_length=255)
    sub = models.CharField(_('Subject'), max_length=255)
    created_at = models.DateTimeField(_('Created at'), auto_now_add=True)

    class Meta:
        verbose_name = _('Shellui identity')
        verbose_name_plural = _('Shellui identities')
        constraints = [
            models.UniqueConstraint(
                fields=('issuer', 'sub'),
                name='uniq_shellui_identity_issuer_sub',
            ),
        ]

    def __str__(self):
        return f'{self.issuer} {self.sub}'
