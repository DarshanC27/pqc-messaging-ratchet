"""Stage 4: the KEM ratchet, first without losses, then with loss, delay and wrong order."""
import random
import unittest
from collections import Counter
from pathlib import Path

from ratchet import braid
from ratchet.braid import CT1, CT2, EK, EK_CT1_ACK, HDR, NONE, WHOLE, BraidError, Config
from ratchet.triple import Design
from sim.campaign import soak_job
from sim.conversation import Conversation
from tests.helpers import FAST, flip
from tools import states

ROOT = Path(__file__).resolve().parent.parent


def start(piece=32, kem=FAST):
    cfg, secret = Config(kem, piece), bytes(range(32))
    return [braid.init(True, secret, cfg), braid.init(False, secret, cfg)], random.Random("braid")


def step(side, sender, rng, change=None):
    """One message from `sender`, delivered at once. Returns the message and the keys that came out on both sides."""
    side[sender], msg, sending_epoch, sent_key = braid.send(side[sender], rng.randbytes(64))
    if change:
        msg = change(msg)
    side[1 - sender], receiving_epoch, read_key = braid.receive(side[1 - sender], msg)
    assert sending_epoch == receiving_epoch
    return msg, sent_key, read_key


class KemRatchet(unittest.TestCase):
    def test_without_losses_both_sides_get_the_same_secrets_in_order(self):
        for kem, piece, count in ((FAST, 32, 2700), (FAST, 64, 1500), (FAST, 128, 900), (FAST, WHOLE, 200), ("mlkem768", 32, 450)):
            side, rng = start(piece, kem)
            made = [[], []]
            for i in range(count):
                _, sent, read = step(side, i % 2, rng)
                made[i % 2] += [sent] if sent else []
                made[1 - i % 2] += [read] if read else []
            shorter = min(map(len, made))
            self.assertGreaterEqual(shorter, 5)
            self.assertEqual(made[0][:shorter], made[1][:shorter])
            self.assertEqual([epoch for epoch, _ in made[0]], list(range(1, len(made[0]) + 1)))
            self.assertEqual(len({key for _, key in made[0]}), len(made[0]))

    def test_one_epoch_taking_turns(self):
        """Alice needs 3 header pieces and 36 key pieces, Bob 30 and 5. Part 1 travels while the key is still on its way."""
        side, rng = start()
        kinds = [Counter(), Counter()]
        for i in range(1000):
            msg, _, _ = step(side, i % 2, rng)
            if msg.epoch > 1:
                break
            kinds[i % 2][msg.type] += 1
        self.assertEqual(kinds[0], {HDR: 3, EK: 29, EK_CT1_ACK: 7, NONE: 4})
        self.assertEqual(kinds[1], {NONE: 2 + 6, CT1: 30, CT2: 5})
        self.assertEqual(i, 86)  # messages in one exchange

    def test_only_the_transitions_in_the_table_happen_and_all_of_them_do(self):
        table = {(a.__name__, z.__name__) for _, a, _, z in braid.TRANSITIONS}
        seen = Counter()
        for seed in range(60):
            c = Conversation(Design("braid", (32, 64)[seed % 2], FAST), "coin", 0.3, 5, f"table/{seed}")
            c.run(250)
            for (_, before, after), times in c.moves.items():
                seen[before, after] += times
        self.assertEqual(set(seen), table)
        self.assertEqual(len(braid.TRANSITIONS), 13)

    def test_the_table_in_the_docs_is_the_table_in_the_code(self):
        self.assertEqual((ROOT / "docs/states.md").read_text(encoding="utf-8"), states.text())

    def test_400_random_conversations_agree_and_never_get_stuck(self):
        """The 100,000 conversations are a saved run (test_8). These are fresh ones."""
        for kem, count in ((FAST, 380), ("mlkem768", 20)):
            out = soak_job((kem, "tests", count))
            for wrong in ("wrong_text", "refused", "different_keys", "stuck", "altered_missed"):
                self.assertEqual(out[wrong], 0, wrong)
            self.assertEqual(out["bad_seeds"], [])

    def test_silence_from_one_side_never_blocks_the_other_for_good(self):
        """In each of the eleven states, 100 messages in a row are lost in both directions. The exchange still goes on."""
        side, rng = start()
        reached = set()
        for _ in range(4000):
            name = type(side[0]).__name__
            if name not in reached:
                reached.add(name)
                for _ in range(100):
                    side[0], *_ = braid.send(side[0], rng.randbytes(64))
                    side[1], *_ = braid.send(side[1], rng.randbytes(64))
            sender = rng.randrange(2)
            if rng.random() < 0.3:
                side[sender], *_ = braid.send(side[sender], rng.randbytes(64))  # lost as well
            else:
                step(side, sender, rng)
        self.assertEqual(len(reached), 11)
        self.assertGreater(side[0].epoch, 15)

    def test_an_altered_piece_of_any_field_is_noticed(self):
        """The tags and the hash inside the exchange, on their own: here the altered piece gets past the message's own tag."""
        for kind, words in ((HDR, "header's tag"), (EK, "hash"), (EK_CT1_ACK, "hash"), (CT1, "ciphertext's tag"), (CT2, "ciphertext's tag")):
            side, rng = start()
            changed = []

            def change(msg):
                if msg.type == kind and not changed:
                    changed.append(msg)
                    return msg._replace(data=flip(msg.data, 77))
                return msg
            with self.assertRaisesRegex(BraidError, words):
                for i in range(200):
                    step(side, i % 2, rng, change)
            self.assertTrue(changed)

    def test_a_late_message_shows_why_the_receiving_epoch_comes_from_the_message(self):
        """The document's code returns the reader's own epoch minus one. For a message that arrives after the reader has
        moved on, that is not the epoch that the sender used, although section 1.1 says the two must be equal."""
        side, rng = start(WHOLE)
        side[0], late, sending_epoch, _ = braid.send(side[0], rng.randbytes(64))
        while side[1].epoch == 1:
            step(side, 0, rng), step(side, 1, rng)
        as_printed = side[1].epoch - 1
        _, receiving_epoch, _ = braid.receive(side[1], late)
        self.assertEqual(receiving_epoch, sending_epoch)
        self.assertNotEqual(as_printed, sending_epoch)

    def test_a_message_from_the_future_is_refused(self):
        side, rng = start()
        with self.assertRaises(BraidError):
            braid.receive(side[1], braid.Msg(9, HDR, 0, bytes(32)))


if __name__ == "__main__":
    unittest.main()
