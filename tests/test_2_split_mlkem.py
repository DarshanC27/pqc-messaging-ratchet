"""Stage 2: ML-KEM-768 in two steps, compared with the `cryptography` package. The 10,000 trials are a saved run (test_8)."""
import random
import unittest
from hashlib import sha3_256

from cryptography.hazmat.primitives.asymmetric.mlkem import MLKEM768PrivateKey
from kyber_py.ml_kem import ML_KEM_768

from ratchet import mlkem_split, standin
from sim.campaign import kem_job
from tests.helpers import flip


class SplitKem(unittest.TestCase):
    def test_100_fresh_agreements_with_the_library(self):
        out = kem_job(("tests", 100))
        for check in ("keys_equal", "they_open_ours", "we_open_theirs", "damaged_equal"):
            self.assertEqual(out[check], 100, check)

    def test_the_two_steps_give_kyber_pys_own_ciphertext(self):
        rng = random.Random(2)
        for _ in range(10):
            dk, seed, vector = mlkem_split.keygen(rng.randbytes(64))
            m = rng.randbytes(32)
            secret, ct1, shared = mlkem_split.encaps1(seed, mlkem_split.key_hash(seed, vector), m)
            ct2 = mlkem_split.encaps2(secret, seed, vector)
            self.assertEqual((len(seed) + 32, len(vector), len(ct1), len(ct2)), (64, 1152, 960, 128))
            self.assertEqual(ML_KEM_768._encaps_internal(vector + seed, m), (shared, ct1 + ct2))

    def test_the_documents_hash_order_does_not_agree_with_the_library(self):
        """The Braid document writes the hash as SHA3-256(seed || vector). FIPS 203 hashes the key as it is sent, and
        that is vector || seed. With the document's order a standard library gets a different secret."""
        rng = random.Random(3)
        seed64 = rng.randbytes(64)
        _, seed, vector = mlkem_split.keygen(seed64)
        for hashed, agrees in ((vector + seed, True), (seed + vector, False)):
            secret, ct1, shared = mlkem_split.encaps1(seed, sha3_256(hashed).digest(), rng.randbytes(32))
            ct = ct1 + mlkem_split.encaps2(secret, seed, vector)
            self.assertEqual(MLKEM768PrivateKey.from_seed_bytes(seed64).decapsulate(ct) == shared, agrees)

    def test_a_key_that_is_not_encoded_correctly_is_refused(self):
        _, seed, vector = mlkem_split.keygen(bytes(64))
        secret, _, _ = mlkem_split.encaps1(seed, mlkem_split.key_hash(seed, vector), bytes(32))
        with self.assertRaises(ValueError):
            mlkem_split.encaps2(secret, seed, b"\xff" * 1152)  # numbers above 3,328 are not allowed

    def test_the_stand_in_has_the_same_shape_and_needs_the_private_key(self):
        rng = random.Random(4)
        shapes = []
        for kem in (mlkem_split, standin):
            dk, seed, vector = kem.keygen(rng.randbytes(64))
            secret, ct1, shared = kem.encaps1(seed, kem.key_hash(seed, vector), rng.randbytes(32))
            ct2 = kem.encaps2(secret, seed, vector)
            shapes.append([len(x) for x in (seed, vector, ct1, ct2, shared)])
            self.assertEqual(kem.decaps(dk, ct1, ct2), shared)
            for bit in (0, 300, 7000):
                self.assertNotEqual(kem.decaps(dk, flip(ct1, bit), ct2), shared)
            self.assertNotEqual(kem.decaps(dk, ct1, flip(ct2, 5)), shared)
            other_dk, _, _ = kem.keygen(rng.randbytes(64))
            self.assertNotEqual(kem.decaps(other_dk, ct1, ct2), shared)
        self.assertEqual(*shapes)


if __name__ == "__main__":
    unittest.main()
