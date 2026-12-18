"""Django admin for wrapped vault key slots."""

from django.contrib import admin

from seven23.models.vault.models import VaultKeySlot


class VaultKeySlotAdmin(admin.ModelAdmin):
    """List wrapped vault key slots in Django admin."""

    list_display = ('user', 'kind', 'label', 'created_at')
    list_filter = ('kind',)
    search_fields = ('user__username', 'user__email', 'label')
    raw_id_fields = ('user',)


admin.site.register(VaultKeySlot, VaultKeySlotAdmin)
