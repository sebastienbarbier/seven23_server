"""
    Admin transactions module
"""
from django.contrib import admin
from seven23.models.transactions.models import DebitsCredits, Change

class DebitsCreditsAdmin(admin.ModelAdmin):
    """DebitsCredits model. ``blob`` stays out of the change form."""
    list_display = ('account', 'category', 'last_edited', 'active')
    list_filter = ('account', 'active')
    exclude = ('blob',)

class ChangeAdmin(admin.ModelAdmin):
    """Change model. ``blob`` stays out of the change form."""
    list_display = ('account', 'last_edited', 'active')
    list_filter = ('account', 'active')
    exclude = ('blob',)

admin.site.register(DebitsCredits, DebitsCreditsAdmin)
admin.site.register(Change, ChangeAdmin)