"""The parts around the ratchet: chat scripts, network model, the theft of keys and the counting."""
import itertools
import pickle
import random
import unittest

from ratchet.triple import Design
from sim.chat import ALICE, PATTERNS
from sim.conversation import Conversation
from tests.helpers import FAST
from tools.analyse import middle, worst


def first(name, count):
    return list(itertools.islice(PATTERNS[name](random.Random(1)), count))


class ChatAndNetwork(unittest.TestCase):
    def test_the_chat_patterns(self):
        self.assertEqual(first("turns", 4), [(0, True), (1, True), (0, True), (1, True)])
        self.assertAlmostEqual(sum(who == ALICE for who, _ in first("ninety", 20_000)) / 20_000, 0.9, delta=0.01)
        bursts = [len(list(run)) for _, run in itertools.groupby(who for who, _ in first("bursts", 20_000))][:-1]
        self.assertEqual((min(bursts), max(bursts)), (1, 20))
        day = [(i % 2, True) for i in range(100)] + [(ALICE, False)] * 50
        self.assertEqual(first("day_off", 300), day + day)

    def test_a_perfect_network_delivers_at_once(self):
        c = Conversation(Design(None), "coin")
        c.run(300)
        c.deliver_due()
        self.assertEqual(c.arrived, list(range(1, 301)))

    def test_losses_and_wrong_order(self):
        c = Conversation(Design(None), "coin", 0.2, 10, "network")
        c.run(4000)
        c.deliver_due(everything=True)
        self.assertAlmostEqual(c.arrived.count(None) / 4000, 0.2, delta=0.03)
        waits = [a - i for i, a in enumerate(c.arrived) if a is not None]
        self.assertAlmostEqual(sum(waits) / len(waits), 11, delta=1)  # 10 on average, rounded up to the next message
        overtaken = sum(any(b is not None and b < a and c.senders[j] == c.senders[i] for j, b in enumerate(c.arrived[i + 1:i + 40], i + 1))
                        for i, a in enumerate(c.arrived) if a is not None)
        self.assertGreater(overtaken, 1000)
        self.assertEqual((c.garbled, c.rejected), ([], []))

    def test_messages_wait_while_the_phone_is_off(self):
        c = Conversation(Design(kem=FAST), "day_off")
        c.run(151)
        self.assertEqual(c.arrived[100:150], [150] * 50)

    def test_the_theft_is_one_copy_at_one_moment(self):
        make = lambda **more: Conversation(Design(kem=FAST), "coin", 0.1, 3, "copy", **more)
        c, twin = make(thefts=(70,)), make()
        c.run(71)
        copies = pickle.dumps(c.stolen)
        c.run(200)
        self.assertEqual(pickle.dumps(c.stolen), copies)  # it does not follow the conversation
        self.assertEqual([(when, side) for when, side, _ in c.stolen], [(70, 0), (70, 1)])
        twin.run(70)
        twin.deliver_due()
        self.assertEqual([state for *_, state in c.stolen], twin.state)

    def test_median_and_worst_5_percent(self):
        self.assertEqual((middle([9, 1, 5]), middle([4, 1, 3, 2])), (5, 2.5))
        self.assertEqual((worst(range(1, 101)), worst(range(1, 21)), worst([7])), (95, 19, 7))


if __name__ == "__main__":
    unittest.main()
