"""Stage 5: the theft of keys and the exposure checker. Several tests break the ratchet on purpose, to see it noticed."""
import itertools
import unittest
from unittest import mock

from ratchet import braid, double, sparse
from ratchet.kdf import ZERO
from ratchet.triple import Design
from sim import exposure
from sim.conversation import Conversation
from sim.exposure import Recording, Thief, predict, try_to_open
from tests.helpers import FAST

DESIGNS = [Design(None), Design("wholekey", 0, FAST)] + [Design("braid", piece, FAST) for piece in (32, 128, braid.WHOLE)]


def steal(design, pattern="coin", loss=0.0, delay=0.0, seed="theft", when=(60, 95, 130), count=500):
    """Returns the conversation, and for each theft: time, side, and what each thief could read (a list of texts or None)."""
    c = Conversation(design, pattern, loss, delay, seed, thefts=when)
    c.run(count)
    c.deliver_due(everything=True)
    recording = Recording(c.senders, c.packets, c.first_bob_key)
    out = []
    for time, victim, state in c.stolen:
        reads = [[Thief(state, victim, recording, solve).read] for solve in (None, c.private.__getitem__)]
        out.append((time, victim, [[read[0](i) for i in range(c.clock)] for read in reads]))
    return c, recording, out


def done_before(c, time, victim):
    """Messages that the copied phone had sent or read before the copy."""
    return [i for i in range(time) if c.senders[i] == victim or (c.arrived[i] is not None and c.arrived[i] <= time)]


def secrets_in(value):
    """Every 32-byte string anywhere inside a state. Longer ones, up to 96 bytes, are cut into parts."""
    if isinstance(value, bytes):
        return {value[at:at + 32] for at in range(0, len(value) - 31, 32)} if len(value) <= 96 else set()
    items = [*value.keys(), *value.values()] if isinstance(value, dict) else value if isinstance(value, (tuple, list, set, frozenset)) else ()
    return set().union(*map(secrets_in, items)) if items else set()


def any_pair_opens(packet, ad, found):
    """Tries every value as a message key, and as a chain key that is moved on by one step, for both ratchets."""
    ec_keys = found | {key for value in found for key in double.chain_step(value)}
    pq_keys = found | {key for value in found for key in sparse.chain_step(value, packet.pq.n)}
    return any(try_to_open.__wrapped__(packet, ad, ec_key, pq_key) for ec_key, pq_key in itertools.product(ec_keys, pq_keys))


class Exposure(unittest.TestCase):
    def tearDown(self):  # the thieves remember results; a test that breaks the ratchet must not leave wrong ones behind
        for memory in (exposure.ec_chain_step, exposure.pq_chain_step, exposure.ec_root_step, exposure.exchange, try_to_open):
            memory.cache_clear()

    def test_without_recovery_every_later_message_is_readable(self):
        """This proves that the checker can read. If it missed one message here, its other answers would mean nothing."""
        for loss, delay in ((0, 0), (0.3, 5)):
            c, _, thefts = steal(Design(recovery=False), loss=loss, delay=delay)
            for time, victim, reads in thefts:
                for texts in reads:
                    self.assertEqual(texts[time:], c.texts[time:])
                    self.assertTrue(all(texts[i] is None for i in done_before(c, time, victim)))

    def test_with_recovery_readability_ends_where_the_new_secret_takes_over(self):
        for design, pattern, (loss, delay) in itertools.product(DESIGNS, ("turns", "ninety", "bursts", "day_off", "coin"), ((0, 0), (0.2, 5))):
            c, _, thefts = steal(design, pattern, loss, delay)
            for time, victim, reads in thefts:
                for quantum, texts in enumerate(reads):
                    self.assertEqual([t is not None for t in texts[time:]], predict(c, victim, time, bool(quantum)),
                                     (design, pattern, loss, time, victim, quantum))
                    self.assertTrue(all(t in (None, c.texts[i]) for i, t in enumerate(texts)))

    def test_taking_turns_the_last_readable_message_is_the_one_before_the_new_secret(self):
        """The same, spelled out for one theft: find the message that first uses the secret made after the copy."""
        c, _, thefts = steal(Design("braid", 32, FAST), "turns")
        time, victim, (_, texts) = thefts[0]
        fresh = next(epoch for when, epoch in c.new_pq[victim] if when >= time)
        first = next(i for i, p in enumerate(c.packets) if p.pq.msg.epoch - 1 == fresh)
        self.assertGreater(first, time)
        self.assertTrue(all(texts[time:first]))
        self.assertFalse(any(texts[first:]))

    def test_no_message_from_before_the_copy_is_readable(self):
        for design in DESIGNS:
            c, _, thefts = steal(design, "coin", 0.2, 5)
            for time, victim, reads in thefts:
                old = done_before(c, time, victim)
                self.assertGreater(len(old), 30)
                for texts in reads:
                    self.assertEqual([i for i in old if texts[i] is not None], [])

    def test_no_old_message_opens_with_any_key_the_thief_can_make(self):
        """The same without trusting the message numbers: every pair of keys within reach is tried on every old message."""
        c, recording, _ = steal(Design("braid", 128, FAST), "coin", 0, 3, when=(40,), count=140)
        tried = 0
        for time, victim, state in c.stolen:
            thief = Thief(state, victim, recording, c.private.__getitem__)
            for i in range(c.clock):
                thief.read(i)
            ec_keys = {k for chain in thief.ec_chains.values() for k in chain[2].values()} | set(thief.ec_kept.values())
            pq_keys = {k for chain in thief.pq_chains.values() for k in chain[2].values()} | set(thief.pq_kept.values())
            self.assertGreater(len(ec_keys), 20)
            for i in done_before(c, time, victim)[-12:]:
                for ec_key, pq_key in itertools.product(ec_keys, pq_keys):
                    self.assertIsNone(try_to_open.__wrapped__(c.packets[i], state.ad, ec_key, pq_key))
                    tried += 1
        self.assertGreater(tried, 5000)

    def test_no_value_in_the_copy_opens_an_old_message(self):
        """Without any knowledge of what the fields mean: every value in the copied state is tried in every role."""
        c, _, _ = steal(Design("braid", 32, FAST), "turns", when=(41, 102), count=110)
        for time, victim, state in c.stolen:
            found = secrets_in(state)
            self.assertGreater(len(found), 8)
            for i in done_before(c, time, victim)[-6:]:
                self.assertFalse(any_pair_opens(c.packets[i], state.ad, found), (time, victim, i))
            upcoming = next(i for i in range(time, c.clock) if c.senders[i] == victim)
            if c.packets[upcoming].ec.key == state.ec.public:  # the same search does open the next message
                self.assertTrue(any_pair_opens(c.packets[upcoming], state.ad, found), (time, victim, upcoming))
                self.control = True
        self.assertTrue(self.control)

    def test_messages_still_on_their_way_to_the_copied_phone_are_readable(self):
        """The exception that follows from accepting late messages: the phone must keep, or be able to make, their keys."""
        c, _, thefts = steal(Design("braid", 32, FAST), "coin", 0.3, 10)
        found = 0
        for time, victim, (texts, _) in thefts:
            handled = set(done_before(c, time, victim))
            found += sum(texts[i] is not None for i in range(time) if i not in handled)
        self.assertGreater(found, 10)

    def test_a_damaged_copy_reads_nothing(self):
        c, recording, _ = steal(Design(recovery=False))
        for time, victim, state in c.stolen:
            bad = state._replace(ec=state.ec._replace(send=ZERO, receive=ZERO, skipped={}))
            thief = Thief(bad, victim, recording, c.private.__getitem__)
            self.assertFalse(any(thief.read(i) for i in range(c.clock)))

    def test_a_quantum_computer_undoes_the_recovery_of_x25519_but_not_of_mlkem(self):
        for design, healed in ((Design(None), False), (Design("braid", 128, FAST), True)):
            c, _, thefts = steal(design, "turns")
            for time, _, (today, later) in thefts:
                self.assertLessEqual(sum(t is not None for t in today[time:]), 3)
                self.assertEqual(all(later[time:]), not healed)

    # -------- broken on purpose
    def test_the_checker_notices_a_new_secret_that_is_not_mixed_in(self):
        real = sparse.root_step
        with mock.patch.object(sparse, "root_step", lambda root, key: real(root, ZERO)):
            c, _, thefts = steal(Design("braid", 128, FAST), "turns")
            time, victim, (_, later) = thefts[0]
            self.assertEqual(c.garbled + c.rejected, [])         # Alice and Bob notice nothing
            thief = Thief(c.stolen[0][2], victim, Recording(c.senders, c.packets, c.first_bob_key), c.private.__getitem__)
            thief.shared_secret = lambda epoch: ZERO             # a thief who knows about the fault
            texts = [thief.read(i) for i in range(time, c.clock)]
        self.assertTrue(all(texts))                              # reads everything
        self.assertNotEqual([t is not None for t in texts], predict(c, victim, time, True))

    def test_the_checker_notices_a_chain_that_keeps_its_old_key(self):
        """A chain key that never changes would open old messages too."""
        real = double.chain_step
        with mock.patch.object(double, "chain_step", lambda chain: (chain, real(chain)[1])), \
                mock.patch.object(exposure, "ec_chain_step", lambda chain: (chain, real(chain)[1])):
            c = Conversation(Design(recovery=False), "turns", thefts=(50,))
            c.run(60)
            recording = Recording(c.senders, c.packets, c.first_bob_key)
            time, victim, state = c.stolen[0]
            thief = Thief(state._replace(ec=state.ec._replace(ns=0, nr=0)), victim, recording)
            self.assertEqual(sum(thief.read(i) is not None for i in done_before(c, time, victim)), 50)


if __name__ == "__main__":
    unittest.main()
