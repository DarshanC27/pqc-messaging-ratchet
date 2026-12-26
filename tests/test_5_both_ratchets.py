"""Both ratchets together, packets as bytes, and altered messages."""
import random
import unittest

from ratchet import braid, triple, wire
from ratchet.kdf import ZERO
from ratchet.triple import Design, Rejected
from sim.conversation import Conversation
from tests.helpers import FAST, flip, hear, pair, say


class BothRatchets(unittest.TestCase):
    def test_a_message_needs_both_keys(self):
        side, rng = pair()
        packet = say(side, 0, b"needs both", rng)
        ec = triple.double.receive_key(side[1].ec, packet.ec, bytes(32))[1]
        pq = triple.sparse.receive_key(side[1].pq, packet.pq)[1]
        head = [side[1].ad, wire.header(packet.ec, packet.pq)]
        self.assertEqual(triple.cipher(ec, pq).decrypt(packet.body, head), b"needs both")
        for wrong in ((ec, ZERO), (ZERO, pq), (pq, ec)):
            with self.assertRaises(triple.InvalidTag):
                triple.cipher(*wrong).decrypt(packet.body, head)

    def test_packets_survive_the_trip_through_bytes(self):
        for design in (Design(None), Design("braid", 32, FAST), Design("braid", braid.WHOLE, FAST), Design("wholekey", 0, FAST)):
            side, rng = pair(design)
            for i in range(300):
                packet = say(side, i % 2, b"text %d" % i, rng)
                self.assertEqual(wire.decode(wire.encode(packet)), packet)
                hear(side, 1 - i % 2, packet, rng)

    def test_every_single_changed_bit_is_refused(self):
        side, rng = pair()
        for i in range(40):
            hear(side, 1 - i % 2, say(side, i % 2, b"warm up", rng), rng)
        data = wire.encode(say(side, 0, b"please keep this as it is", rng))
        refused = 0
        for bit in range(len(data) * 8):
            try:
                triple.decrypt(side[1], wire.decode(flip(data, bit)), bytes(32))
            except (Rejected, ValueError):
                refused += 1
        self.assertEqual(refused, len(data) * 8)
        self.assertEqual(hear(side, 1, wire.decode(data), rng), b"please keep this as it is")

    def test_a_message_without_its_post_quantum_part_is_refused(self):
        side, rng = pair()
        with self.assertRaises(Rejected):
            triple.decrypt(side[1], say(side, 0, b"text", rng)._replace(pq=None), bytes(32))
        side, rng = pair(Design(None))
        with self.assertRaises(Rejected):
            triple.decrypt(side[1], say(side, 0, b"text", rng)._replace(pq=say(pair()[0], 0, b"text", rng).pq), bytes(32))

    def test_a_key_of_zeros_in_the_header_is_refused(self):
        """X25519 with this key always gives zeros, so the "secret" would be known to everybody."""
        for design in (Design(None), Design(kem=FAST)):
            side, rng = pair(design)
            packet = say(side, 0, b"text", rng)
            with self.assertRaises(Rejected):
                triple.decrypt(side[1], packet._replace(ec=packet.ec._replace(key=bytes(32))), bytes(32))

    def test_random_bytes_never_crash_the_reader(self):
        side, rng = pair()
        real = [wire.encode(say(side, 0, b"text", rng)) for _ in range(5)]
        fuzz = random.Random(5)
        for i in range(4000):
            data = bytearray(real[i % 5])
            for _ in range(fuzz.randint(1, 6)):
                data[fuzz.randrange(min(48, len(data)))] = fuzz.randrange(256)
            data = bytes(data[:fuzz.randint(0, len(data))]) if i % 3 == 0 else bytes(data)
            try:
                triple.decrypt(side[1], wire.decode(data), bytes(32))
                self.assertIn(data, real)
            except (Rejected, ValueError):
                pass

    def test_an_altered_piece_is_detected_and_the_conversation_goes_on(self):
        """Every third message has one bit changed in its piece. All are refused, and the exchange still finishes."""
        side, rng = pair()
        refused, i = 0, 0
        while min(s.pq.send_epoch for s in side) < 2:
            packet = say(side, i % 2, b"message %d" % i, rng)
            if i % 3 == 0 and packet.pq.msg.data:
                bad = packet._replace(pq=packet.pq._replace(msg=packet.pq.msg._replace(data=flip(packet.pq.msg.data, i % 256))))
                with self.assertRaises(Rejected):
                    triple.decrypt(side[1 - i % 2], bad, bytes(32))
                refused += 1  # the good copy never arrives: to the reader this message is lost
            else:
                self.assertEqual(hear(side, 1 - i % 2, packet, rng), b"message %d" % i)
            i += 1
            self.assertLess(i, 1000)
        self.assertGreater(refused, 50)

    def test_altered_messages_in_a_rough_network(self):
        c = Conversation(Design("braid", 64, FAST), "coin", 0.2, 5, "altered", alter=0.2)
        c.run(1500)
        self.assertGreater(c.caught, 200)
        self.assertEqual((c.missed, c.garbled, c.rejected), (0, [], []))
        self.assertGreater(c.epoch(), 5)

    def test_the_whole_key_design_agrees_too(self):
        for seed in range(30):
            c = Conversation(Design("wholekey", 0, FAST), "coin", (0, 0.2, 0.5)[seed % 3], (0, 5)[seed % 2], f"whole/{seed}")
            c.run(500)
            self.assertEqual((c.garbled, c.rejected, c.same_keys()), ([], [], True))
            self.assertGreaterEqual(c.epoch(), 3)


if __name__ == "__main__":
    unittest.main()
