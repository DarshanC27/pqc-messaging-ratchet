"""A fast stand-in for ML-KEM-768, only for simulations. It gives no post-quantum security.

It has the same functions and the same sizes as `mlkem_split`, so the rest of the code can't tell them apart. Inside it is
X25519 with padding. That makes it quick, while the shared secret still can't be found without the private key, so a thief
in the simulator gets nothing for free.
"""
from hashlib import sha3_256, sha3_512, shake_256

from . import x25519

SEED, VECTOR, CT1, CT2, SECRET = 32, 1152, 960, 128, 32


def keygen(random64):
    seed = x25519.public(random64[:32])
    vector = shake_256(b"vector" + random64).digest(VECTOR)
    return random64 + seed + vector, seed, vector


def key_hash(seed, vector):
    return sha3_256(vector + seed).digest()


def _expand(shared, public, hek):
    both = sha3_512(shared + public + hek).digest()
    return both[:32], both[32:]


def encaps1(seed, hek, random32):
    public = x25519.public(random32)
    secret, inner = _expand(x25519.shared(random32, seed), public, hek)
    return inner, public + shake_256(b"part 1" + inner).digest(CT1 - 32), secret


def encaps2(encaps_secret, seed, vector):
    return shake_256(b"part 2" + encaps_secret + key_hash(seed, vector)).digest(CT2)


def decaps(dk, ct1, ct2):
    private, reject, seed, vector = dk[:32], dk[32:64], dk[64:96], dk[96:]
    hek = key_hash(seed, vector)
    secret, inner = _expand(x25519.shared(private, ct1[:32]), ct1[:32], hek)
    if ct1[32:] == shake_256(b"part 1" + inner).digest(CT1 - 32) and ct2 == encaps2(inner, seed, vector):
        return secret
    return shake_256(reject + ct1 + ct2).digest(32)  # like ML-KEM: a wrong ciphertext gives a wrong secret, not an error
