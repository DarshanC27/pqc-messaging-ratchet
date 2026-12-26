"""X25519 (RFC 7748) on plain bytes, from the `cryptography` package."""
from functools import lru_cache

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey


@lru_cache(maxsize=256)  # loading a key costs as much as using it, and each one is used two or three times
def _load(private):
    return X25519PrivateKey.from_private_bytes(private)


def public(private):
    return _load(private).public_key().public_bytes_raw()


def shared(private, public_key):
    return _load(private).exchange(X25519PublicKey.from_public_bytes(public_key))
