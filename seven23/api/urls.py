"""
	urls.py : routes from api/
"""
from django.urls import include, path
from django.contrib import admin

from seven23.api.views import api_health, api_init
from seven23.api.users.views import delete_user, user_profile

admin.autodiscover()

urlpatterns = [
    # Server instance configuration, including the Shellui Identity URL.
    path('init', api_init, name='api.init'),
    # Container health check: unauthenticated, checks the database connection.
    path('health', api_health, name='api.health'),
    # Set of entrypoint for v1 resources.
    path('v1/accounts', include('seven23.api.accounts.urls')),
    path('v1/categories', include('seven23.api.categories.urls')),
    path('v1/changes', include('seven23.api.changes.urls')),
    path('v1/currencies', include('seven23.api.currencies.urls')),
    path('v1/debitscredits', include('seven23.api.debitscredits.urls')),
    path('v1/user/', user_profile, name='api.user'),
    path('v1/user/delete', delete_user, name='api.user.delete'),
    path('v1/user/delete/', delete_user),
    path('v1/vault/', include('seven23.api.vault.urls')),
]
