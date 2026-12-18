"""Mint Shellui RS256 access tokens against an in-memory JWKS."""

import json
import time

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from django.conf import settings
from django.core.cache import cache
from jwt.algorithms import RSAAlgorithm
from rest_framework.test import APIClient

from seven23.auth.jwks import JwksCache, clear_jwks_cache, set_jwks_cache


class ShelluiApiTestMixin:  # pylint: disable=too-few-public-methods
    """Install an in-memory JWKS and an API client for Bearer tests."""

    def setUp(self):  # pylint: disable=invalid-name
        """Install the API client and the in-memory signing keys."""
        super().setUp()
        self.client = APIClient()
        self.keys = ShelluiKeySet()
        self.keys.install()
        cache.clear()
        self.addCleanup(clear_jwks_cache)
        self.addCleanup(cache.clear)


class ShelluiKeySet:
    """One RSA key and a JWKS document the authentication class will trust."""

    def __init__(self, kid='test-key'):
        self.private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.kid = kid
        self.calls = 0
        self.document = {'keys': [self.jwk(kid)]}
        self._n = 0

    def jwk(self, kid):
        """Public JWK for this key, labeled with ``kid``."""
        data = json.loads(RSAAlgorithm.to_jwk(self.private.public_key()))
        data['kid'] = kid
        data['alg'] = 'RS256'
        data['use'] = 'sig'
        return data

    def fetch(self, url):  # pylint: disable=unused-argument
        """Count a JWKS download and return the current document."""
        self.calls += 1
        return self.document

    def install(self):
        """Point the process-wide JWKS cache at this key set."""
        set_jwks_cache(JwksCache(
            url=settings.SHELLUI_JWKS_URL,
            fetch=self.fetch,
            lifespan=900,
        ))

    def token(self, *, kid=None, drop=(), **overrides):
        """Return a signed access token. ``drop`` removes claims after overrides."""
        self._n += 1
        now = int(time.time())
        claims = {
            'iss': settings.SHELLUI_ISSUER,
            'aud': settings.SHELLUI_AUDIENCE,
            'exp': now + 300,
            'iat': now,
            'auth_time': now,
            'jti': f'jti-{self._n}',
            'sub': f'user-{self._n}',
            'token_type': 'access',
            'email': f'person-{self._n}@seven23.test',
            'email_verified': True,
            'user_metadata': {
                'is_company_owner': False,
                'is_staff': False,
            },
        }
        if settings.SHELLUI_COMPANY_ID is not None:
            claims['company_id'] = settings.SHELLUI_COMPANY_ID
        claims.update(overrides)
        for name in drop:
            claims.pop(name, None)
        return jwt.encode(
            claims,
            self.private,
            algorithm='RS256',
            headers={'kid': kid or self.kid},
        )

    def authorization(self, **kwargs):
        """WSGI header dict for ``client.get(path, **headers)``."""
        return {'HTTP_AUTHORIZATION': f'Bearer {self.token(**kwargs)}'}
