"""Django admin for wrapped vault key slots.

Wrapped material (salt, iv, wrapped key) is not shown. Operators can see
which factor exists without opening the ciphertext.
"""

from django.contrib import admin

from seven23.models.vault.models import VaultKeySlot


class VaultKeySlotAdmin(admin.ModelAdmin):
    """List vault key slot metadata. Wrapped keys are not on this screen."""

    list_display = ('user', 'kind', 'label', 'created_at')
    list_filter = ('kind',)
    search_fields = ('user__username', 'user__email', 'label')
    raw_id_fields = ('user',)
    exclude = ('salt', 'iv', 'wrapped_key')
    readonly_fields = ('user', 'kind', 'label', 'credential_id', 'kdf_params', 'created_at')

    def has_add_permission(self, request):
        return False


admin.site.register(VaultKeySlot, VaultKeySlotAdmin)
