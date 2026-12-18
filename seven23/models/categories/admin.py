"""
    Admin code for categories module
"""

from django.contrib import admin
from seven23.models.categories.models import Category

class CategoryAdmin(admin.ModelAdmin):
    """
        Deliver category model. ``blob`` stays out of the change form.
    """
    list_display = ('account', 'active')
    exclude = ('blob',)

admin.site.register(Category, CategoryAdmin)
