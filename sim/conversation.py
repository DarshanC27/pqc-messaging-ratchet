"""One simulated conversation: a chat script, two ratchets, and a network in between.

Time is counted in messages: message number i is sent at time i. The network loses a message with a fixed chance and delays
the others by a random time. A phone that is off gets its messages, in order, when it comes back on.

The same seed always gives the same conversation. The chat and the network have their own random stream, so two designs
with the same seed see the same messages lost.
"""
import heapq
import random
from collections import Counter

from ratchet import braid, triple, wholekey

from .chat import ALICE, BOB, PATTERNS

DRAWS_PQ = {braid.KeysUnsampled: braid.KeysSampled, braid.HeaderReceived: braid.Ct1Sampled,
            wholekey.Waiting: wholekey.KeySent, wholekey.KeyReceived: wholekey.CiphertextSent}


class Conversation:
    def __init__(self, design, pattern, loss=0.0, delay=0.0, seed="0", thefts=(), alter=0.0):
        """`thefts` are the times at which to copy the keys of both phones. A copy at time t is taken when everything that
        was due has been read and just before message t is sent. `alter` is the chance that the network changes one bit of
        a message."""
        self.design = design
        self.thefts = set(thefts)
        self.stolen = []         # (time, side, complete copy of that side's state)
        self.network = random.Random(f"{seed}/network")
        self.keys = random.Random(f"{seed}/keys")
        self.script = PATTERNS[pattern](random.Random(f"{seed}/chat"))
        self.loss, self.delay, self.alter = loss, delay, alter
        self.state = list(triple.start(design, *(self.keys.randbytes(32) for _ in range(3))))
        self.clock = 0           # messages sent so far
        self.waiting = ([], [])  # on the way to Alice, on the way to Bob: heaps of (time due, message number)

        # What an eavesdropper records:
        self.senders, self.packets = [], []

        # What only the simulator knows, to check the others against:
        self.texts = []
        self.arrived = []        # when each message was read, or None
        self.rejected = []       # messages that arrived but could not be opened: (number, reason)
        self.garbled = []        # messages that opened to the wrong text
        self.caught, self.missed = 0, 0  # altered messages that were refused, and that were not
        self.moves = Counter()   # how often the KEM ratchet went from one state to another
        self.first_bob_key = self.state[BOB].ec.public
        self.private = {self.state[side].ec.public: self.state[side].ec.private for side in (ALICE, BOB)}
        self.step = {self.first_bob_key: 0, self.state[ALICE].ec.public: 1}  # X25519 key -> its place in the root chain
        self.new_ec = ([], [])   # for each side: (time, step) of every new X25519 key
        self.new_pq = ([], [])   # for each side: (time, epoch) of every key pair or ciphertext it made
        self.roots = ({}, {})    # for each side: epoch -> root key, to compare the two sides

    def run(self, count):
        for _ in range(count):
            self.send_next()

    def calm_down(self):
        """From here on nothing is lost, delayed or altered, everybody is online, and they take turns."""
        self.loss = self.delay = self.alter = 0.0
        self.script = PATTERNS["turns"](None)

    def send_next(self):
        sender, bob_on = next(self.script)
        self.deliver_due(bob_on)
        i = self.clock
        if i in self.thefts:
            self.stolen += [(i, side, self.state[side]) for side in (ALICE, BOB)]  # states never change, so this is a copy
        text = b"%s's message %d" % ((b"Alice", b"Bob")[sender], i)
        old = self.state[sender]
        new, packet = triple.encrypt(old, text, self.keys.randbytes(64))
        self.state[sender] = new
        if old.pq and type(old.pq.scka) is not type(new.pq.scka):
            before, after = type(old.pq.scka), type(new.pq.scka)
            self.moves["sends", before.__name__, after.__name__] += 1
            if DRAWS_PQ.get(before) is after:
                self.new_pq[sender].append((i, new.pq.scka.epoch))
            self.roots[sender][new.pq.epoch] = new.pq.root
        self.senders.append(sender)
        self.packets.append(packet)
        self.texts.append(text)
        self.arrived.append(None)
        self.clock = i + 1
        if self.network.random() >= self.loss:
            due = i + 0.5 + (self.network.expovariate(1 / self.delay) if self.delay else 0)
            heapq.heappush(self.waiting[1 - sender], (due, i))

    def deliver_due(self, bob_on=True, everything=False):
        for side in (ALICE, BOB):
            waiting = self.waiting[side]
            while waiting and (everything or (waiting[0][0] <= self.clock and (bob_on or side == ALICE))):
                self.deliver(side, heapq.heappop(waiting)[1])

    def deliver(self, side, i):
        old, packet = self.state[side], self.packets[i]
        altered = self.alter and self.network.random() < self.alter
        if altered:
            packet = change_one_bit(packet, self.network)
        try:
            new, text = triple.decrypt(old, packet, self.keys.randbytes(32))
        except triple.Rejected as error:
            if altered:
                self.caught += 1  # to the ratchet this is the same as a lost message
            else:
                self.rejected.append((i, str(error)))
            return
        self.missed += bool(altered)
        self.state[side] = new
        self.arrived[i] = self.clock
        if text != self.texts[i]:
            self.garbled.append(i)
        if new.ec.public != old.ec.public:
            self.step[new.ec.public] = step = self.step[new.ec.peer] + 1
            self.private[new.ec.public] = new.ec.private
            self.new_ec[side].append((self.clock, step))
        if new.pq and type(new.pq.scka) is not type(old.pq.scka):
            self.moves["receives", type(old.pq.scka).__name__, type(new.pq.scka).__name__] += 1
            self.roots[side][new.pq.epoch] = new.pq.root

    def epoch(self):
        """The newest epoch that both sides already use for sending."""
        return min(state.pq.send_epoch for state in self.state)

    def same_keys(self):
        """Do both sides have the same root key for every epoch that both have reached?"""
        a, b = self.roots
        return all(a[e] == b[e] for e in a.keys() & b.keys())


def change_one_bit(packet, rng):
    """Flips one random bit of the piece in this packet, or of the encrypted text if there is no piece."""
    def flip(data):
        at = rng.randrange(len(data))
        return data[:at] + bytes((data[at] ^ 1 << rng.randrange(8),)) + data[at + 1:]
    if packet.pq and packet.pq.msg.data:
        return packet._replace(pq=packet.pq._replace(msg=packet.pq.msg._replace(data=flip(packet.pq.msg.data))))
    return packet._replace(body=flip(packet.body))
