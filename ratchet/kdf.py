"""HMAC-SHA-256 (RFC 2104) and HKDF-SHA-256 (RFC 5869): the only key derivation used in this project."""
from hmac import digest

ZERO = bytes(32)


def mac(key, message):
    return digest(key, message, "sha256")


def hkdf(salt, key_material, info, length):
    prk = digest(salt, key_material, "sha256")
    out = block = digest(prk, info + b"\x01", "sha256")
    count = 2
    while len(out) < length:
        block = digest(prk, block + info + bytes((count,)), "sha256")
        out += block
        count += 1
    return out[:length]
