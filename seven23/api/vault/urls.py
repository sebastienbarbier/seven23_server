"""Vault routes."""

from django.urls import path

from seven23.api.vault.views import (
    vault_detail,
    vault_migrate,
    vault_slot_create,
    vault_slot_delete,
)


urlpatterns = [
    path('', vault_detail, name='api.vault'),
    path('migrate/', vault_migrate, name='api.vault.migrate'),
    path('slots/', vault_slot_create, name='api.vault.slots'),
    path('slots/<int:slot_id>/', vault_slot_delete, name='api.vault.slot'),
]
