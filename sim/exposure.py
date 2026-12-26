"""The exposure checker: a thief who has a copy of one phone's keys and a recording of everything that was sent.

The thief really tries. It moves the stolen chains forward, rebuilds later secrets with the stolen private keys and the
recorded pieces, and tries to open each message. A message counts as readable only if its tag fits.

There are two thieves. One has only the copy and the recording. The other also has a quantum computer: the simulator hands
it the private key behind every X25519 public key in the recording, which is what Shor's algorithm would find.

`predict` works out, from the simulator's own knowledge and without any key, where readability should end. Both must agree.
"""
from bisect import bisect_right
from functools import lru_cache

from cryptography.exceptions import InvalidTag

from ratchet import braid, double, sparse, triple, wholekey, wire, x25519
from ratchet.chunker import add_chunk, message, new_decoder
from ratchet.kdf import ZERO

from .chat import ALICE, BOB

# Many thieves walk the same chains. These remember results for equal inputs, which saves time and changes nothing.
ec_chain_step = lru_cache(maxsize=1 << 15)(double.chain_step)
pq_chain_step = lru_cache(maxsize=1 << 15)(sparse.chain_step)
ec_root_step = lru_cache(maxsize=1 << 13)(double.root_step)
exchange = lru_cache(maxsize=1 << 13)(x25519.shared)


@lru_cache(maxsize=1 << 15)
def try_to_open(packet, ad, ec_key, pq_key):
    """The text, or None if these keys don't fit."""
    try:
        return triple.cipher(ec_key, pq_key).decrypt(packet.body, [ad, wire.header(packet.ec, packet.pq)])
    except InvalidTag:
        return None


class Recording:
    """Everything that was sent, lost messages included. Only public information goes in here."""

    def __init__(self, senders, packets, first_bob_key):
        self.senders, self.packets = senders, packets
        # The X25519 keys take turns in the root chain: Bob's first key, Alice's first, Bob's second, Alice's second ...
        seen = {side: list(dict.fromkeys(p.ec.key for s, p in zip(senders, packets) if s == side)) for side in (ALICE, BOB)}
        self.keys = {0: first_bob_key}
        self.keys.update({2 * i + 1: key for i, key in enumerate(seen[ALICE])})
        self.keys.update({2 * i + 2: key for i, key in enumerate(k for k in seen[BOB] if k != first_bob_key)})
        self.place = {key: place for place, key in self.keys.items()}
        self.pieces = {}
        for side, packet in zip(senders, packets):
            if packet.pq and packet.pq.msg.data:
                msg = packet.pq.msg
                self.pieces.setdefault((side, msg.epoch, msg.type), {})[msg.index] = msg.data

    def field(self, side, epoch, kind, size, piece):
        """Puts one field together from its recorded pieces, or returns None if there aren't enough."""
        decoder = new_decoder(size, piece)
        for index, data in self.pieces.get((side, epoch, kind), {}).items():
            decoder = add_chunk(decoder, index, data)
        return message(decoder)


class Thief:
    def __init__(self, stolen, victim, recording, solve=None):
        """`solve` turns an X25519 public key into its private key, or is None for a thief without a quantum computer."""
        self.stolen, self.victim, self.recording, self.solve = stolen, victim, recording, solve
        ec = stolen.ec
        self.root = ec.root
        self.place = recording.place[ec.peer] + 1 if ec.peer in recording.place else 0
        self.newest = ec.public
        self.ec_chains = {ec.public: [ec.send, ec.ns, {}]}
        if ec.receive or ec.peer:
            self.ec_chains[ec.peer] = [ec.receive, ec.nr, {}]
        self.ec_kept = {where: key for where, (key, _) in ec.skipped.items()}
        pq = stolen.pq
        if pq:
            self.pq_root, self.epoch = pq.root, pq.epoch
            self.pq_chains = {(e, victim): [chain, n + 1, {}] for e, (chain, n) in pq.send.items()}
            self.pq_chains.update({(e, 1 - victim): [chain, n + 1, {}] for e, (chain, n) in pq.receive.items()})
            self.pq_kept = {where: key for where, (key, _) in pq.skipped.items()}

    def read(self, i):
        """The text of recorded message number `i`, or None."""
        packet, sender = self.recording.packets[i], self.recording.senders[i]
        pq_key = ZERO
        if packet.pq:
            pq_key = self.pq_key(packet.pq.msg.epoch - 1, sender, packet.pq.n)
            if pq_key is None:
                return None
        ec_key = self.ec_key(packet.ec.key, sender, packet.ec.n)
        if ec_key is None:
            return None
        return try_to_open(packet, self.stolen.ad, ec_key, pq_key)

    # -------- the X25519 ratchet
    def ec_key(self, public, sender, n):
        if sender != self.victim and (public, n) in self.ec_kept:
            return self.ec_kept[public, n]
        while public not in self.ec_chains and self.next_ec_chain():
            pass
        return walk(self.ec_chains.get(public), n, lambda chain, _: ec_chain_step(chain))

    def next_ec_chain(self):
        """Takes the next step in the root chain. That needs one of the two private keys behind it."""
        public = self.recording.keys.get(self.place + 1)
        if public is None:
            return False
        if self.newest == self.stolen.ec.public:
            dh = exchange(self.stolen.ec.private, public)
        elif self.solve:
            dh = exchange(self.solve(self.newest), public)
        else:
            return False
        self.root, chain = ec_root_step(self.root, dh)
        self.ec_chains[public] = [chain, 0, {}]
        self.newest, self.place = public, self.place + 1
        return True

    # -------- the ML-KEM ratchet
    def pq_key(self, epoch, sender, n):
        if sender != self.victim and (epoch, n) in self.pq_kept:
            return self.pq_kept[epoch, n]
        while epoch > self.epoch and self.next_epoch():
            pass
        return walk(self.pq_chains.get((epoch, sender)), n, pq_chain_step)

    def next_epoch(self):
        """Works out the next epoch's secret. That needs the private ML-KEM key, if it was in the copy."""
        secret = self.shared_secret(self.epoch + 1)
        if secret is None:
            return False
        self.pq_root, to_bob, to_alice = sparse.root_step(self.pq_root, secret)
        self.epoch += 1
        self.pq_chains[self.epoch, ALICE] = [to_bob, 1, {}]
        self.pq_chains[self.epoch, BOB] = [to_alice, 1, {}]
        return True

    def shared_secret(self, epoch):
        scka, other = self.stolen.pq.scka, 1 - self.victim
        dk = getattr(scka, "dk", None)
        if dk is None or scka.epoch != epoch:
            return None
        kem, piece = braid.KEMS[scka.cfg.kem], scka.cfg.piece
        if self.stolen.pq.exchange == "wholekey":
            both = self.recording.pieces.get((other, epoch, wholekey.CIPHERTEXT), {}).get(0)
            ct1, ct2 = (both[:kem.CT1], both[kem.CT1:-braid.TAG]) if both else (None, None)
        else:
            ct1 = self.recording.field(other, epoch, braid.CT1, kem.CT1, piece)
            ct2 = self.recording.field(other, epoch, braid.CT2, kem.CT2 + braid.TAG, piece)
            ct2 = ct2 and ct2[:kem.CT2]
        if not ct1 or not ct2:
            return None
        return braid.output_key(kem.decaps(dk, ct1, ct2), epoch)


def walk(chain, n, step):
    """Message key `n` of a chain, or None. A chain only runs forward, so keys from before the copy can't be reached."""
    if chain is None or not chain[0]:
        return None
    key, at, made = chain
    if at <= n:
        while at <= n:
            key, made[at] = step(key, at)
            at += 1
        chain[0], chain[1] = key, at
    return made.get(n)


def predict(conversation, victim, when, quantum):
    """For each message, from the simulator's own notes: can a thief who copied `victim` at time `when` read it?

    Readability ends with the first secret that the victim made after the copy. Covers messages sent from then on.
    """
    fresh_step = _first_after(conversation.new_ec[victim], when + 1)
    fresh_epoch = _first_after(conversation.new_pq[victim], when)
    out = []
    for packet in conversation.packets[when:]:
        ec = quantum or conversation.step[packet.ec.key] < fresh_step
        out.append(bool(ec and (packet.pq is None or packet.pq.msg.epoch - 1 < fresh_epoch)))
    return out


def _first_after(events, when):
    at = bisect_right(events, (when, -1))
    return events[at][1] if at < len(events) else float("inf")
