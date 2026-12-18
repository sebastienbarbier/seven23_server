"""JWKS cache for Shellui Identity.

A fresh cache answers from memory, including for a ``kid`` it has never seen.
Unknown keys do not trigger a network call until the cache expires, so a
burst of random ``kid`` values cannot pin a worker on HTTP. A refresh runs
outside the cache lock, follows no redirects, and stops after a small body.
"""

import json
import threading
import time

import jwt
import requests
from django.conf import settings
from jwt.algorithms import RSAAlgorithm
from requests import RequestException


# A real JWKS document is a few kilobytes. Anything larger is not a key set.
MAX_JWKS_BYTES = 65536
CONNECT_TIMEOUT_SECONDS = 2
READ_TIMEOUT_SECONDS = 5
REFRESH_BACKOFF_SECONDS = 5


class JwksError(Exception):
    """The JWKS document could not be fetched or did not contain the key."""


class UnknownSigningKey(JwksError):
    """The token ``kid`` is absent from the current JWKS document."""

    def __init__(self, kid):
        super().__init__(kid)
        self.kid = kid


def fetch_jwks(url):
    """Download a JWKS document. Raises ``JwksError`` or ``RequestException``."""
    response = requests.get(
        url,
        timeout=(CONNECT_TIMEOUT_SECONDS, READ_TIMEOUT_SECONDS),
        allow_redirects=False,
        stream=True,
    )
    try:
        if response.status_code >= 300:
            raise JwksError('JWKS endpoint returned a redirect or an error')
        response.raise_for_status()
        chunks = []
        size = 0
        for chunk in response.iter_content(8192):
            if not chunk:
                continue
            size += len(chunk)
            if size > MAX_JWKS_BYTES:
                raise JwksError('JWKS document is too large')
            chunks.append(chunk)
        payload = json.loads(b''.join(chunks).decode('utf-8'))
    finally:
        response.close()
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
        self._refresh_failed_at = None
        self._lock = threading.Lock()
        self._refresh_lock = threading.Lock()

    def _fresh(self):
        if self._fetched_at is None:
            return False
        return (self._clock() - self._fetched_at) < self.lifespan

    def _backoff_active(self):
        if self._refresh_failed_at is None:
            return False
        return (self._clock() - self._refresh_failed_at) < REFRESH_BACKOFF_SECONDS

    def _cached_or_raise(self, kid):
        """Return a cached key, or raise without touching the network."""
        key = self._keys.get(kid)
        if key is not None:
            return key
        if self._keys:
            raise UnknownSigningKey(kid)
        raise JwksError('Unable to fetch JWKS')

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
        self._refresh_failed_at = None

    def _download(self):
        """Fetch and store a document. The cache lock is not held here."""
        try:
            document = self._fetch(self.url)
        except JwksError:
            with self._lock:
                self._refresh_failed_at = self._clock()
            raise
        except (RequestException, ValueError, TypeError, UnicodeError) as exc:
            with self._lock:
                self._refresh_failed_at = self._clock()
            raise JwksError('Unable to fetch JWKS') from exc
        if not isinstance(document, dict):
            with self._lock:
                self._refresh_failed_at = self._clock()
            raise JwksError('JWKS document is not an object')
        with self._lock:
            try:
                self._store(document)
            except (jwt.InvalidKeyError, ValueError, TypeError) as exc:
                self._refresh_failed_at = self._clock()
                raise JwksError('JWKS document has no usable RSA key') from exc

    def get_key(self, kid):
        """Return the public key for ``kid``.

        A fresh cache never calls the network. An expired cache refreshes
        once for every waiter (single-flight) and then serves the new set.
        """
        if not isinstance(kid, str) or not kid:
            raise UnknownSigningKey(kid)
        with self._lock:
            if self._fresh():
                key = self._keys.get(kid)
                if key is None:
                    raise UnknownSigningKey(kid)
                return key
            if self._backoff_active():
                return self._cached_or_raise(kid)

        with self._refresh_lock:
            with self._lock:
                if self._fresh():
                    key = self._keys.get(kid)
                    if key is None:
                        raise UnknownSigningKey(kid)
                    return key
                if self._backoff_active():
                    return self._cached_or_raise(kid)
            self._download()

        with self._lock:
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
