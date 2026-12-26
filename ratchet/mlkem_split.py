"""ML-KEM-768 with encapsulation in two steps. Study code: it is NOT constant-time and must never protect anything real.

The arithmetic, sampling, hashing and encoding all come from the kyber-py package. This file only puts the lines of FIPS
203's K-PKE.Encrypt (Algorithm 14) in a different order:

  step 1 needs the 32-byte seed and the hash of the key, and gives the first 960 bytes of the ciphertext and the secret;
  step 2 needs the 1,152-byte vector as well, and gives the last 128 bytes.

Joined together, the two parts are an ordinary ML-KEM-768 ciphertext.
"""
from hashlib import sha3_256

from kyber_py.ml_kem import ML_KEM_768 as K

SEED, VECTOR, CT1, CT2, SECRET = 32, 1152, 960, 128, 32


def keygen(random64):
    """Returns the private key, the seed and the vector. The usual public key is vector followed by seed."""
    ek, dk = K._keygen_internal(random64[:32], random64[32:])
    return dk, ek[VECTOR:], ek[:VECTOR]


def key_hash(seed, vector):
    """H(ek) as FIPS 203 defines it: over the vector, then the seed."""
    return sha3_256(vector + seed).digest()


def encaps1(seed, hek, random32):
    """Returns what step 2 will need, ciphertext part 1, and the shared secret."""
    shared, r = K._G(random32 + hek)
    y_hat, counter = _y_hat(r)
    e1, _ = K._generate_error_vector(r, K.eta_2, counter)
    u = (K._generate_matrix_from_seed(seed, transpose=True) @ y_hat).from_ntt() + e1
    return random32 + r, u.compress(K.du).encode(K.du), shared


def encaps2(encaps_secret, seed, vector):
    """Returns ciphertext part 2."""
    message, r = encaps_secret[:32], encaps_secret[32:]
    t_hat = K.M.decode_vector(vector, K.k, 12, is_ntt=True)
    if t_hat.encode(12) != vector:
        raise ValueError("the key vector is not encoded correctly")  # the modulus check of FIPS 203, section 7.2
    y_hat, counter = _y_hat(r)
    e2, _ = K._generate_polynomial(r, K.eta_2, counter + K.k)
    v = t_hat.dot(y_hat).from_ntt() + e2 + K.R.decode(message, 1).decompress(1)
    return v.compress(K.dv).encode(K.dv)


def decaps(dk, ct1, ct2):
    return K.decaps(dk, ct1 + ct2)


def _y_hat(r):
    y, counter = K._generate_error_vector(r, K.eta_1, 0)
    return y.to_ntt(), counter
