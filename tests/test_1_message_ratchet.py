"""Stage 1: a new key for every message, late messages, and limits on stored keys."""
import ast
import pickle
import random
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from ratchet import double, kdf, sparse, triple, x25519
from ratchet.triple import Design, Rejected
from tests.helpers import FAST, hear, pair, say

ROOT = Path(__file__).resolve().parent.parent
CLASSICAL = Design(None)


class MessageRatchet(unittest.TestCase):
    def test_hkdf_agrees_with_the_library(self):
        rng = random.Random(1)
        for length in (32, 64, 96):
            salt, key, info = rng.randbytes(32), rng.randbytes(32), rng.randbytes(20)
            self.assertEqual(kdf.hkdf(salt, key, info, length), HKDF(hashes.SHA256(), length, salt, info).derive(key))

    def test_x25519_agrees_with_rfc_7748(self):
        """The test vector of section 6.1."""
        alice = bytes.fromhex("77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a")
        bob = bytes.fromhex("5dab087e624a8a4b79e17f8b83800ee66f3bb1292618b6fd1c2f8b27ff88e0eb")
        shared = "4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742"
        self.assertEqual(x25519.public(alice).hex(), "8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a")
        self.assertEqual(x25519.public(bob).hex(), "de9edb7d7b7dc1b4d35b61c2ece435373f8343c85b78674dadfc7e146f882b4f")
        self.assertEqual(x25519.shared(alice, x25519.public(bob)).hex(), shared)
        self.assertEqual(x25519.shared(bob, x25519.public(alice)).hex(), shared)

    def test_1000_messages_in_order(self):
        for design in (CLASSICAL, Design(kem=FAST)):
            side, rng = pair(design)
            for i in range(1000):
                sender = rng.randrange(2)
                text = b"message %d" % i
                self.assertEqual(hear(side, 1 - sender, say(side, sender, text, rng), rng), text)

    def test_1000_messages_out_of_order(self):
        for design in (CLASSICAL, Design(kem=FAST)):
            side, rng = pair(design)
            waiting, read = [], 0
            for i in range(1000):
                sender = rng.randrange(2)
                waiting.append((1 - sender, b"message %d" % i, say(side, sender, b"message %d" % i, rng)))
                while len(waiting) > 40 or (i == 999 and waiting):
                    reader, text, packet = waiting.pop(rng.randrange(len(waiting)))
                    self.assertEqual(hear(side, reader, packet, rng), text)
                    read += 1
            self.assertEqual(read, 1000)

    def test_bob_may_write_first(self):
        side, rng = pair()
        for i in range(5):
            self.assertEqual(hear(side, 0, say(side, 1, b"hello %d" % i, rng), rng), b"hello %d" % i)
        self.assertEqual(hear(side, 1, say(side, 0, b"hi", rng), rng), b"hi")

    def test_every_message_has_its_own_key(self):
        state, keys = pair(CLASSICAL)[0][0].ec, set()
        for _ in range(1000):
            state, _, key = double.send_key(state)
            keys.add(key)
        self.assertEqual(len(keys), 1000)

    def test_a_message_opens_only_once(self):
        side, rng = pair()
        first, second = say(side, 0, b"one", rng), say(side, 0, b"two", rng)
        hear(side, 1, second, rng)
        hear(side, 1, first, rng)  # late, from the stored keys
        for packet in (first, second):
            with self.assertRaises(Rejected):
                triple.decrypt(side[1], packet, bytes(32))

    def test_a_gap_that_is_too_large_is_refused(self):
        for design in (CLASSICAL, Design(kem=FAST)):
            side, rng = pair(design)
            hear(side, 1, say(side, 0, b"start", rng), rng)
            for _ in range(double.MAX_SKIP):
                last_allowed = say(side, 0, b"lost", rng)
            too_far = [say(side, 0, b"lost", rng) for _ in range(2)][-1]
            with self.assertRaises(Rejected):
                triple.decrypt(side[1], too_far, bytes(32))
            self.assertEqual(hear(side, 1, last_allowed, rng), b"lost")

    def test_stored_keys_have_a_limit_in_number_and_in_age(self):
        side, rng = pair()
        for _ in range(4):
            for _ in range(600):
                say(side, 0, b"lost", rng)
            hear(side, 1, say(side, 0, b"arrives", rng), rng)
            self.assertLessEqual(len(side[1].ec.skipped), double.MAX_STORED)
            self.assertLessEqual(len(side[1].pq.skipped), double.MAX_STORED)
        self.assertEqual(len(side[1].ec.skipped), double.MAX_STORED)
        stored = {k: (b"key", at) for k, at in (("old", 0), ("new", 900))}
        self.assertEqual(list(double.forget(stored, double.MAX_AGE + 1)), ["new"])

    def test_the_functions_change_nothing_they_are_given(self):
        side, rng = pair()
        for i in range(120):
            sender, random64, random32 = rng.randrange(2), rng.randbytes(64), rng.randbytes(32)
            before = pickle.dumps(side)
            new, packet = triple.encrypt(side[sender], b"text", random64)
            self.assertEqual(triple.encrypt(side[sender], b"text", random64), (new, packet))  # same input, same output
            read = triple.decrypt(side[1 - sender], packet, random32)
            self.assertEqual(triple.decrypt(side[1 - sender], packet, random32), read)
            self.assertEqual(pickle.dumps(side), before)
            side[sender], side[1 - sender] = new, read[0]

    def test_no_clock_network_file_or_random_source_in_the_protocol(self):
        allowed = {"__future__", "bisect", "cryptography", "functools", "hashlib", "hmac", "kyber_py", "numpy", "typing"}
        for path in sorted((ROOT / "ratchet").glob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else []
                for name in names:
                    self.assertIn(name.split(".")[0], allowed, f"{path.name} imports {name}")
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    self.assertNotIn(node.func.id, ("open", "input", "print", "exec", "eval"), path.name)
                if isinstance(node, ast.Attribute):
                    self.assertNotIn(node.attr, ("random_bytes", "generate", "urandom"), path.name)

    def test_the_skip_loop_as_printed_in_the_document_gives_the_wrong_key(self):
        """Double Ratchet document, section 5.6: the loop runs until N equals the message's number, and then steps once
        more. The sender counts from 1 and uses key n for message n. So the reader would be one key ahead."""
        chain = bytes(range(32))
        _, sender_key = sparse.chain_step(chain, 1)      # the sender's first message: N becomes 1, key 1
        n, reader_chain = 0, chain
        while n < 1:                                     # SkipMessageKeys(until = header.n)
            n += 1
            reader_chain, _ = sparse.chain_step(reader_chain, n)
        _, reader_key = sparse.chain_step(reader_chain, n + 1)
        self.assertNotEqual(reader_key, sender_key)


if __name__ == "__main__":
    unittest.main()
