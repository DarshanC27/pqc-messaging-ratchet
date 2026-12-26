"""Small things that several tests need."""
import random

from ratchet import triple
from ratchet.triple import Design

FAST = "standin"  # the quick stand-in for ML-KEM, see ratchet/standin.py


def pair(design=Design(kem=FAST), seed="test"):
    """Alice, Bob and a random stream. Test keys only: anyone can make them again."""
    rng = random.Random(f"test keys/{seed}")
    alice, bob = triple.start(design, rng.randbytes(32), rng.randbytes(32), rng.randbytes(32))
    return [alice, bob], rng


def say(side, sender, text, rng):
    """`sender` encrypts. Returns the packet, and moves the sender's state on."""
    side[sender], packet = triple.encrypt(side[sender], text, rng.randbytes(64))
    return packet


def hear(side, reader, packet, rng):
    side[reader], text = triple.decrypt(side[reader], packet, rng.randbytes(32))
    return text


def flip(data, bit):
    at = bit // 8
    return data[:at] + bytes((data[at] ^ 1 << bit % 8,)) + data[at + 1:]
