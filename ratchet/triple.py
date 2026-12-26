"""Both ratchets together: the Triple Ratchet (Double Ratchet document, section 6).

The X25519 ratchet and the ML-KEM ratchet each make a key for every message. The message is encrypted with a key that needs
both, so a reader has to break both. That key is used once.
"""
from typing import NamedTuple

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESSIV

from . import double, sparse, wire
from .braid import BraidError, Config
from .kdf import ZERO, hkdf

INFO = b"PostQuantumLabP06 Triple Ratchet"


class Rejected(Exception):
    """The message can't be opened. The receiver keeps its old state, as if the message had never arrived."""


class Design(NamedTuple):
    """What a conversation uses. `exchange` None means X25519 only. `recovery` False switches every new secret off."""
    exchange: str | None = "braid"
    piece: int = 32
    kem: str = "mlkem768"
    recovery: bool = True


class Party(NamedTuple):
    ec: double.Double
    pq: sparse.Sparse | None
    ad: bytes


class Packet(NamedTuple):
    ec: double.Header
    pq: sparse.PqHeader | None
    body: bytes


def start(design, secret32, alice_random32, bob_random32, ad=b"alice,bob"):
    """Both sides at the start of a conversation. A real messenger would get `secret32` and Bob's first X25519 key from an
    authenticated handshake such as PQXDH. That part is left out of this project."""
    both = hkdf(ZERO, secret32, INFO + b" start", 64)
    bob = double.init_bob(both[:32], bob_random32)
    alice = double.init_alice(both[:32], bob.public, alice_random32)
    if not design.recovery:
        alice, bob = double.without_recovery(alice, bob)
    pq = [None, None]
    if design.exchange and design.recovery:
        pq = [sparse.init(me, both[32:], design.exchange, Config(design.kem, design.piece)) for me in (True, False)]
    return Party(alice, pq[0], ad), Party(bob, pq[1], ad)


def cipher(ec_key, pq_key):
    """The one-time cipher of one message. AES-256-SIV is one of the two kinds that the document recommends."""
    return AESSIV(hkdf(pq_key, ec_key, INFO, 64))


def encrypt(state, text, random64):
    """Returns (state, packet)."""
    ec, ec_header, ec_key = double.send_key(state.ec)
    pq, pq_header, pq_key = state.pq, None, ZERO
    if pq:
        pq, pq_header, pq_key = sparse.send_key(pq, random64)
    head = wire.header(ec_header, pq_header)
    return Party(ec, pq, state.ad), Packet(ec_header, pq_header, cipher(ec_key, pq_key).encrypt(text, [state.ad, head]))


def decrypt(state, packet, random32):
    """Returns (state, text), or raises Rejected. The state only moves on if the whole message is genuine."""
    if (packet.pq is None) != (state.pq is None):
        raise Rejected("the post-quantum part is missing, or should not be there")
    try:
        ec, ec_key = double.receive_key(state.ec, packet.ec, random32)
        pq, pq_key = state.pq, ZERO
        if pq:
            pq, pq_key = sparse.receive_key(pq, packet.pq)
        text = cipher(ec_key, pq_key).decrypt(packet.body, [state.ad, wire.header(packet.ec, packet.pq)])
    except (InvalidTag, BraidError, double.TooFar, ValueError) as error:
        raise Rejected(str(error) or "the message was altered") from error
    return Party(ec, pq, state.ad), text
