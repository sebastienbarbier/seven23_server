Authentication
==============

API authentication is a Shellui Identity access token. Seven23 does not accept a username and password, and it does not issue its own API tokens. Django admin still uses a local session for operators created with ``createsuperuser``.

Send the token on every API call:

.. code:: shell

    curl -X GET "https://seven23.io/api/v1/user/" \
      -H "accept: application/json" \
      -H "Authorization: Bearer ACCESS_TOKEN"

The token is an RS256 JWT. Seven23 loads the public keys from ``SHELLUI_JWKS_URL`` (by default ``<SHELLUI_ISSUER>/.well-known/jwks.json``), caches them for 15 minutes, and does not call the network again for a ``kid`` that is missing from a fresh cache. A removed key stops being trusted when that cache expires. The fetch does not follow redirects. It checks:

- ``iss`` equals ``SHELLUI_ISSUER`` (default ``https://id.eu.shellui.com``)
- ``aud`` equals ``SHELLUI_AUDIENCE`` (default ``shellui``)
- ``exp``, ``iat`` and a non-empty ``jti``
- ``exp - iat`` is at most 15 minutes (Identity access tokens default to 5 minutes; app tokens are capped at 15)
- ``token_type`` is ``access`` (refresh tokens and app tokens are rejected)
- ``company_id`` matches ``SHELLUI_COMPANY_ID``. ``8`` and ``"8"`` are the same company. A missing or blank value means company ``8``. Set ``SHELLUI_COMPANY_ID=none`` to skip the check for a single-tenant private issuer. ``none`` refuses to start when the issuer host is a public ``*.shellui.com`` host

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

- Adoption of a v1 user requires ``email_verified`` to be the boolean ``true``, and exactly one local user who is not staff and not a superuser, has no Shellui link, and has the same email, ignoring case. That user is linked. This is how a v1 account keeps its data after the address has been verified by Identity.
- If the verification claim is missing or not ``true``, Seven23 creates a new user and does not touch existing rows. When an unlinked user with that email owns accounts, it refuses the token instead, so nobody lands in an empty account and believes their data is lost.
- Staff and superusers are never adopted by email. Link an operator with ``python manage.py link_shellui_user <username> --sub <Shellui user id>``. If that person already signed in and got an empty account, the command moves the link. It refuses when the new account holds data.
- If several adoptable users share that email, the only one that owns accounts is linked. When none or several own accounts, Seven23 refuses the token. It does not guess which account to take, and it does not create a new one.
- Otherwise it creates a user with the email from the token, a generated username, and no usable password, then links ``(issuer, sub)``.

A later token updates ``User.email`` only when ``email_verified`` is true and no other user already has that address.

``shellui_is_company_owner`` and ``shellui_is_staff`` on ``GET /api/v1/user/`` repeat the token ``user_metadata`` booleans. They are display hints. They are not Django's ``is_staff`` and they do not authorize any route. Do not treat them as an admin decision: Identity may allow a person to edit their own metadata.

Profile and deletion
--------------------

``GET`` and ``PATCH /api/v1/user/`` read and update the Seven23 profile (``first_name``, ``avatar``, ``auto_sync``, ``key_verified``, ``social_networks``). Email is read-only. ``key_verified`` is a top-level boolean the signed-in user sets after saving a recovery key (``{"key_verified": true}``). A nested ``profile`` object is ignored. The write applies only to the caller.

``DELETE /api/v1/user/`` and ``DELETE /api/v1/user/delete`` remove the local user and cascaded Seven23 data. The access token must carry ``auth_time`` from an interactive sign-in in the last five minutes (``SHELLUI_STEP_UP_MAX_AGE``). A refresh keeps the old ``auth_time``, so it is not enough. There is no Seven23 password.

Ledger access
-------------

List and retrieve return categories, changes, and debits/credits for accounts the caller owns or is a guest of. Create and update accept an ``account`` only when the caller owns it or is a guest with permission ``W``. A guest with ``R`` can read those rows, including the opaque ``blob``, and cannot write. The server does not know whether the client shared an account key, so a read guest receives the stored blob.

Guests do not receive ``Account.name`` or ``preferences`` from ``/api/v1/accounts``. That list is owners only.

Vault
-----

``/api/v1/vault/`` stores wrapped key slots only (``passkey_prf``, ``passphrase``, ``recovery_key``). The server never accepts a plaintext ``cipher``. Field lengths are capped, and a user can store at most eight slots. Deleting the last remaining slot is rejected. Deleting a ``recovery_key``, or the slot that would leave only one, requires the same recent ``auth_time`` as account deletion. One user cannot read or delete another user's slots. ``POST /api/v1/vault/migrate/`` converts a v1 user: it stores the first slot and every re-encrypted ``preferences``, ``blob`` and ``social_networks`` value in one transaction. It answers 409 and writes nothing when a vault exists or when the data changed since the client read it. Django admin lists the slot metadata and does not render ``salt``, ``iv``, or ``wrapped_key``.

What the server stores in the clear
------------------------------------

Account names, emails, the ledger graph (which rows share an account or category, and when they were edited), and any ``blob``, ``preferences``, or ``social_networks`` value a client sent are readable by the database and by a Django operator. The server does not encrypt those columns and does not check that a blob is ciphertext. Privacy holds when every client encrypts before it posts. Admin change forms omit ``blob``, ``preferences``, ``social_networks``, and wrapped vault keys so a routine support session does not open them. Terms HTML on ``GET /api/init`` is sanitized. API documentation (``/swagger/``, ``/redoc/``, ``/schema/``) requires a Django staff session unless ``DEBUG`` is true.
