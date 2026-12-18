"""Shellui settings helpers that do not import Django.

Hosted EU defaults live in ``seven23.settings``. Self-hosted servers override
the same environment variables. A missing or blank ``SHELLUI_COMPANY_ID``
keeps company ``8``. The sentinel ``none`` disables the filter for a
single-tenant Identity server and is rejected when the issuer is a public
Shellui host.
"""

import re
from urllib.parse import urlparse


_INTEGER_COMPANY_ID = re.compile(r'-?\d+\Z')
_DISABLE_COMPANY_FILTER = frozenset({'none', 'off', 'disabled'})
_PUBLIC_SHELLUI_HOSTS = frozenset({'shellui.com'})


def normalize_company_id(value):
    """Return an int, a non-empty string, or None.

    Integers and integer-looking strings compare as the same company.
    Booleans are rejected so ``True`` is not treated as company ``1``.
    Empty values mean "do not filter on company_id".
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if _INTEGER_COMPANY_ID.fullmatch(text):
            return int(text)
        return text
    return None


def company_ids_match(expected, actual):
    """True when no company filter is configured, or the claim matches it."""
    expected_id = normalize_company_id(expected)
    if expected_id is None:
        return True
    return normalize_company_id(actual) == expected_id


class CompanyFilterError(ValueError):
    """The company filter cannot be turned off for this issuer."""


def issuer_hostname(issuer):
    """Hostname of an issuer URL, or an empty string."""
    if not isinstance(issuer, str):
        return ''
    return (urlparse(issuer.strip()).hostname or '').lower()


def is_public_shellui_issuer(issuer):
    """True for the hosted Shellui identity hosts."""
    host = issuer_hostname(issuer)
    if not host:
        return False
    if host in _PUBLIC_SHELLUI_HOSTS or host.endswith('.shellui.com'):
        return True
    return False


def resolve_company_filter(env_is_set, raw_value, issuer):
    """Return the company id to require, or None when the filter is off.

    A missing or blank value is company ``8`` (hosted EU). ``none`` turns the
    filter off for a private issuer. A public Shellui issuer cannot disable it.
    """
    if (
        not env_is_set
        or raw_value is None
        or (isinstance(raw_value, str) and not raw_value.strip())
    ):
        return normalize_company_id('8')
    if isinstance(raw_value, str) and raw_value.strip().lower() in _DISABLE_COMPANY_FILTER:
        if is_public_shellui_issuer(issuer):
            raise CompanyFilterError(
                'SHELLUI_COMPANY_ID cannot be disabled for a public Shellui issuer. '
                'Hosted EU uses 8.'
            )
        return None
    company_id = normalize_company_id(raw_value)
    if company_id is None and is_public_shellui_issuer(issuer):
        raise CompanyFilterError(
            'SHELLUI_COMPANY_ID cannot be empty for a public Shellui issuer. '
            'Hosted EU uses 8.'
        )
    return company_id
