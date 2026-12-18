"""Shellui settings helpers that do not import Django.

Hosted EU defaults live in ``seven23.settings``. Self-hosted servers override
the same environment variables. An empty ``SHELLUI_COMPANY_ID`` disables the
company filter for a single-tenant identity-service.
"""

import re


_INTEGER_COMPANY_ID = re.compile(r'-?\d+\Z')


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
