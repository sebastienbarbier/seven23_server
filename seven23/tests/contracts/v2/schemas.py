"""
Frozen JSON shapes for API v2 (``settings.API_VERSION == [2, 0, 0]``).

Resource payloads (accounts, categories, changes, currencies, debits and
credits) kept the v1 field names. Init, auth and the user profile changed
with the Shellui migration, so those shapes are the v2 contract.
"""

from seven23.tests.contracts.shapes import AnyOf, DictOf, ListOf, Nullable, Optional

# Keep in sync with seven23.settings.API_VERSION
CONTRACT_API_VERSION = [2, 0, 0]

ISO_DATE = str  # YYYY-MM-DD
ISO_DATETIME = str  # YYYY-MM-DDTHH:MM:SS[.ffffff]Z


SHELLUI_INIT_V2 = {
    'identity_url': str,
    'company_id': Nullable(AnyOf(int, str)),
    'admin_url': str,
}


INIT_V2 = {
    'version': str,
    'api_version': ListOf(int, allow_empty=False),
    'saas': bool,
    'allow_account_creation': bool,
    'contact': Nullable(str),
    'subscription': AnyOf(bool, dict),
    'shellui': SHELLUI_INIT_V2,
    'terms_and_conditions_date': Nullable(ISO_DATE),
    'terms_and_conditions': Nullable(str),
    # saas and subscription are always false since the Stripe removal.
}


USER_V2 = {
    'id': int,
    'email': str,
    'first_name': str,
    'avatar': str,
    'auto_sync': bool,
    'key_verified': bool,
    'social_networks': str,
    'shellui_is_company_owner': bool,
    'shellui_is_staff': bool,
    'has_vault': bool,
}


VAULT_SLOT_V2 = {
    'id': int,
    'kind': str,
    'label': str,
    'credential_id': Nullable(str),
    'salt': str,
    'iv': str,
    'wrapped_key': str,
    'kdf_params': Nullable(DictOf(True)),
    'created_at': ISO_DATETIME,
}


VAULT_V2 = {
    'has_vault': bool,
    'version': int,
    'key_slots': ListOf(VAULT_SLOT_V2),
}


ACCOUNT_V1 = {
    'id': int,
    'name': str,
    'create': ISO_DATE,
    'currency': int,
    'currencies': ListOf(int),
    'archived': bool,
    'public': bool,
    'preferences': str,
}


BLOB_RESOURCE_V1 = {
    'id': int,
    'account': int,
    'blob': str,
    'active': bool,
    'last_edited': ISO_DATETIME,
    'deleted': bool,
}


# DebitsCredits serializer drops null keys (category may be omitted).
DEBITSCREDITS_V1 = {
    'id': int,
    'account': int,
    'blob': str,
    'active': bool,
    'last_edited': ISO_DATETIME,
    'deleted': bool,
    'category': Optional(int),
}


CURRENCY_V1 = {
    'id': int,
    'name': str,
    'code': Nullable(str),
    'sign': str,
    'space': bool,
    'after_amount': bool,
}


# Typical DRF validation / auth error payloads
DRF_DETAIL_V1 = {
    'detail': str,
}

DRF_VALIDATION_V1 = DictOf(AnyOf(ListOf(str), str, DictOf(AnyOf(ListOf(str), str))))
