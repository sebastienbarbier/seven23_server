#!/usr/bin/env bash
# Local Compose only. Creates an RS256 key on a volume, then starts Identity.
# The private key is not stored in git. Seven23 only accepts RS256, so a
# DEBUG Identity process still needs this key (otherwise it signs with HS256
# and publishes an empty JWKS).
set -euo pipefail

KEY_DIR="${IDENTITY_DEV_KEY_DIR:-/keys}"
KEY_FILE="${KEY_DIR}/jwt_private.pem"
mkdir -p "${KEY_DIR}"

if [ ! -s "${KEY_FILE}" ]; then
  python - "${KEY_FILE}" << 'PY'
import sys
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

destination = sys.argv[1]
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
pem = key.private_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PrivateFormat.PKCS8,
    encryption_algorithm=serialization.NoEncryption(),
)
with open(destination, "wb") as handle:
    handle.write(pem)
PY
  chmod 600 "${KEY_FILE}"
fi

JWT_PRIVATE_KEY="$(cat "${KEY_FILE}")"
export JWT_PRIVATE_KEY
exec /app/tools/docker-entrypoint.sh "$@"
