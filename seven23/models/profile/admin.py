"""
    Terms and Conditions administration
"""
from django.contrib import admin
from seven23.models.profile.models import Profile

class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'key_verified', 'last_api_call')
    exclude = ('social_networks',)


admin.site.register(Profile, ProfileAdmin)