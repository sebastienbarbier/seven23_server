"""JWKS cache for Shellui Identity.

Keys are kept in memory and refreshed when a token names a ``kid`` that is
not cached, which is how a signing-key rotation becomes visible. A lifespan
also drops the cache so a removed key is not trusted forever.
"""

import threading
import time

import jwt
import requests
from django.conf import settings
from jwt.algorithms import RSAAlgorithm
from requests import RequestException


class JwksError(Exception):
    """The JWKS document could not be fetched or did not contain the key."""


class UnknownSigningKey(JwksError):
    """The token ``kid`` is absent even after a refresh."""

    def __init__(self, kid):
        super().__init__(kid)
        self.kid = kid


def fetch_jwks(url):
    """Download a JWKS document. Raises ``requests.RequestException`` on failure."""
    response = requests.get(url, timeout=5)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise JwksError('JWKS document is not an object')
    return payload


class JwksCache:  # pylint: disable=too-few-public-methods
    """Thread-safe RSA key cache keyed by ``kid``. ``get_key`` is the API."""

    def __init__(self, url, fetch=fetch_jwks, lifespan=900, clock=time.monotonic):
        self.url = url
        self._fetch = fetch
        self.lifespan = lifespan
        self._clock = clock
        self._keys = {}
        self._fetched_at = None
        self._lock = threading.Lock()

    def _fresh(self):
        if self._fetched_at is None:
            return False
        return (self._clock() - self._fetched_at) < self.lifespan

    def _store(self, document):
        keys = {}
        for jwk in document.get('keys') or []:
            if not isinstance(jwk, dict):
                continue
            if jwk.get('kty') != 'RSA':
                continue
            if jwk.get('alg') not in (None, 'RS256'):
                continue
            if jwk.get('use') not in (None, 'sig'):
                continue
            kid = jwk.get('kid')
            if not isinstance(kid, str) or not kid:
                continue
            keys[kid] = RSAAlgorithm.from_jwk(jwk)
        self._keys = keys
        self._fetched_at = self._clock()

    def _refresh(self):
        try:
            document = self._fetch(self.url)
        except (RequestException, ValueError, TypeError) as exc:
            raise JwksError('Unable to fetch JWKS') from exc
        if not isinstance(document, dict):
            raise JwksError('JWKS document is not an object')
        try:
            self._store(document)
        except (jwt.InvalidKeyError, ValueError, TypeError) as exc:
            raise JwksError('JWKS document has no usable RSA key') from exc

    def get_key(self, kid):
        """Return the public key for ``kid``, refreshing once if needed."""
        if not isinstance(kid, str) or not kid:
            raise UnknownSigningKey(kid)
        with self._lock:
            if self._fresh() and kid in self._keys:
                return self._keys[kid]
            self._refresh()
            key = self._keys.get(kid)
            if key is None:
                raise UnknownSigningKey(kid)
            return key


class _CacheSlot:  # pylint: disable=too-few-public-methods
    """Process-wide JWKS cache. Tests replace ``current``."""

    current = None
    lock = threading.Lock()


def get_jwks_cache():
    """Return the process-wide cache for the configured JWKS URL."""
    url = settings.SHELLUI_JWKS_URL
    with _CacheSlot.lock:
        if _CacheSlot.current is None or _CacheSlot.current.url != url:
            _CacheSlot.current = JwksCache(url)
        return _CacheSlot.current


def set_jwks_cache(cache):
    """Replace the process-wide cache. Tests use this to avoid the network."""
    with _CacheSlot.lock:
        _CacheSlot.current = cache


def clear_jwks_cache():
    """Drop the process-wide cache."""
    set_jwks_cache(None)
