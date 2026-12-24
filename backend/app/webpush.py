"""Web Push: message encryption (RFC 8291) and server identification with VAPID (RFC 8292).

Create the key this needs once, and put it in the backend settings:
    python -m app.webpush
"""

import base64
import os
import time
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

RECORD_SIZE = 4096
# After this many seconds an undelivered alert is old news.
TTL_SECONDS = 3600


def b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def b64decode(value: str) -> bytes:
    return base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)


def private_key(encoded: str) -> ec.EllipticCurvePrivateKey:
    raw = b64decode(encoded)
    if len(raw) != 32:
        raise ValueError("The key must be 32 bytes")
    return ec.derive_private_key(int.from_bytes(raw, "big"), ec.SECP256R1())


def public_bytes(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )


def parse_receiver_keys(p256dh: str, auth: str) -> tuple[ec.EllipticCurvePublicKey, bytes]:
    """Raise ValueError when a browser key cannot be used."""
    point, secret = b64decode(p256dh), b64decode(auth)
    if len(point) != 65 or len(secret) != 16:
        raise ValueError("Invalid subscription keys")
    return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point), secret


def _hkdf(salt: bytes, secret: bytes, info: bytes, length: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(secret)


def encrypt(message: bytes, p256dh: str, auth: str, *, sender=None, salt: bytes | None = None) -> bytes:
    """`sender` and `salt` are random for every message. Only the test sets them."""
    receiver, secret = parse_receiver_keys(p256dh, auth)
    sender = sender or ec.generate_private_key(ec.SECP256R1())
    salt = salt or os.urandom(16)
    sender_point = public_bytes(sender)
    info = b"WebPush: info\x00" + b64decode(p256dh) + sender_point
    key = _hkdf(secret, sender.exchange(ec.ECDH(), receiver), info, 32)
    content_key = _hkdf(salt, key, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, key, b"Content-Encoding: nonce\x00", 12)
    header = salt + RECORD_SIZE.to_bytes(4, "big") + bytes([len(sender_point)]) + sender_point
    return header + AESGCM(content_key).encrypt(nonce, message + b"\x02", None)


def headers_for(endpoint: str, vapid_key: str, contact: str) -> dict:
    parts = urlsplit(endpoint)
    key = private_key(vapid_key)
    claims = {"aud": f"{parts.scheme}://{parts.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": contact}
    return {
        "Authorization": f"vapid t={jwt.encode(claims, key, algorithm='ES256')}, k={b64encode(public_bytes(key))}",
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": str(TTL_SECONDS),
        "Urgency": "high",
    }


if __name__ == "__main__":
    number = ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value
    print(f"SENTINEL_VAPID_PRIVATE_KEY={b64encode(number.to_bytes(32, 'big'))}")
