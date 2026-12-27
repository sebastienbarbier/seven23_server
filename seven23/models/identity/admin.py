"""Django admin for Shellui identity links."""

from django.contrib import admin

from seven23.models.identity.models import ShelluiIdentity


class ShelluiIdentityAdmin(admin.ModelAdmin):
    """List Shellui subject links in Django admin."""

    list_display = ('user', 'issuer', 'sub', 'created_at')
    search_fields = ('user__username', 'user__email', 'issuer', 'sub')
    raw_id_fields = ('user',)


admin.site.register(ShelluiIdentity, ShelluiIdentityAdmin)
