Authentication
==============

API authentication is a Shellui Identity access token. Seven23 does not accept a username and password, and it does not issue its own API tokens. Django admin still uses a local session for operators created with ``createsuperuser``.

Send the token on every API call:

.. code:: shell

    curl -X GET "https://seven23.io/api/v1/user/" \
      -H "accept: application/json" \
      -H "Authorization: Bearer ACCESS_TOKEN"

The token is an RS256 JWT. Seven23 loads the public keys from ``SHELLUI_JWKS_URL`` (by default ``<SHELLUI_ISSUER>/.well-known/jwks.json``), caches them, and fetches again when the token ``kid`` is not in that cache. It checks:

- ``iss`` equals ``SHELLUI_ISSUER`` (default ``https://id.eu.shellui.com``)
- ``aud`` equals ``SHELLUI_AUDIENCE`` (default ``shellui``)
- ``exp``, ``iat`` and a non-empty ``jti``
- ``token_type`` is ``access`` (refresh tokens and app tokens are rejected)
- ``company_id`` matches ``SHELLUI_COMPANY_ID`` when that variable is set. ``8`` and ``"8"`` are the same company. An empty ``SHELLUI_COMPANY_ID`` skips this check for a single-tenant Identity server

``GET /api/init`` advertises the values a client needs:

.. code:: json

    {
      "shellui": {
        "identity_url": "https://id.eu.shellui.com",
        "company_id": 8,
        "admin_url": "https://admin.shellui.com"
      }
    }

First sign-in
-------------

Seven23 stores one ``(issuer, sub)`` link per local user. The pair is unique.

On the first accepted token for that pair:

- If exactly one local user has no Shellui link and the same email, ignoring case, that user is linked. This is how a v1 account keeps its data.
- If several unlinked users share that email, Seven23 refuses the token. It does not guess which account to take, and it does not create a new one.
- Otherwise it creates a user with the email from the token, a generated username, and no usable password, then links ``(issuer, sub)``.

``is_company_owner`` and ``is_staff`` on ``GET /api/v1/user/`` come from the token ``user_metadata`` claims. They are not the Django staff flag.

Profile and deletion
--------------------

``GET`` and ``PATCH /api/v1/user/`` read and update the Seven23 profile (``first_name``, ``avatar``, ``auto_sync``, ``key_verified``, ``social_networks``). Email is taken from the token.

``DELETE /api/v1/user/`` and ``DELETE /api/v1/user/delete`` remove the local user and cascaded Seven23 data. There is no password confirmation. The caller is already authenticated by the Bearer token.

Vault
-----

``/api/v1/vault/`` stores wrapped key slots only (``passkey_prf``, ``passphrase``, ``recovery_key``). The server never accepts a plaintext ``cipher``. Deleting the last remaining slot for a user is rejected, and one user cannot read or delete another user's slots.
