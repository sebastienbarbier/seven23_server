"""Extra rate limits for destructive and vault routes.

The default user and anonymous throttles cover ordinary sync. These scopes
are tighter because a stolen access token should not be able to fire deletes
or fill the vault as fast as the client can send requests.
"""

from rest_framework.throttling import UserRateThrottle


class _MethodThrottle(UserRateThrottle):
    """Apply ``scope`` only for the listed HTTP methods."""

    methods = ()

    def allow_request(self, request, view):
        if request.method not in self.methods:
            return True
        return super().allow_request(request, view)


class VaultWriteThrottle(_MethodThrottle):
    """Limit slot creation and deletion per user."""

    scope = 'vault_write'
    methods = ('POST', 'DELETE')


class AccountDeleteThrottle(_MethodThrottle):
    """Limit account deletion attempts per user."""

    scope = 'account_delete'
    methods = ('DELETE',)
