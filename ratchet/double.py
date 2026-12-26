"""The message ratchet with X25519: the Double Ratchet (Signal, revision 4, 2025), used here only to make message keys.

A new key for every message comes from a chain that only runs forward. Whenever the other side shows a new X25519 key, both
sides mix a new shared secret into the root and start new chains. That is what makes a stolen copy go out of date.
"""
from typing import NamedTuple

from . import x25519
from .kdf import ZERO, hkdf, mac

INFO = b"PostQuantumLabP06 Double Ratchet"
MAX_SKIP = 1000    # the largest gap in one chain that a message may open
MAX_STORED = 1000  # keys kept for late messages; the oldest goes first
MAX_AGE = 1000     # a kept key is deleted after this many further received messages


class TooFar(Exception):
    """A message asks for more skipped keys than the limit allows, or for a key that is gone."""


class Header(NamedTuple):
    key: bytes  # the sender's current X25519 public key
    pn: int     # messages in the sender's previous chain
    n: int      # number of this message in its chain


class Double(NamedTuple):
    private: bytes
    public: bytes
    peer: bytes     # the other side's newest X25519 public key, or b""
    root: bytes
    send: bytes     # sending chain key
    receive: bytes  # receiving chain key, or b""
    ns: int
    nr: int
    pn: int
    skipped: dict   # (peer key, number) -> (message key, when it was stored)
    seen: int       # messages received so far


def root_step(root, dh):
    out = hkdf(root, dh, INFO + b" root", 64)
    return out[:32], out[32:]


def chain_step(chain):
    """Returns the next chain key and this message's key."""
    return mac(chain, b"\x02"), mac(chain, b"\x01")


def _first_chain(secret):
    """Bob's first sending chain, so that he may write before he has heard from Alice (section 3.3 allows this)."""
    return hkdf(ZERO, secret, INFO + b" first chain", 32)


def init_alice(secret, bob_public, random32):
    root, chain = root_step(secret, x25519.shared(random32, bob_public))
    return Double(random32, x25519.public(random32), bob_public, root, chain, _first_chain(secret), 0, 0, 0, {}, 0)


def init_bob(secret, bob_private):
    return Double(bob_private, x25519.public(bob_private), b"", secret, _first_chain(secret), b"", 0, 0, 0, {}, 0)


def without_recovery(alice, bob):
    """Gives Bob his receiving chain at the start. No side ever sees a new X25519 key, so nobody makes another one, and the
    ratchet never recovers from a theft. Only for testing the exposure checker."""
    root, chain = root_step(bob.root, x25519.shared(bob.private, alice.public))
    return alice, bob._replace(peer=alice.public, root=root, receive=chain)


def send_key(state):
    """Returns (state, header, message key)."""
    chain, key = chain_step(state.send)
    return state._replace(send=chain, ns=state.ns + 1), Header(state.public, state.pn, state.ns), key


def receive_key(state, header, random32):
    """Returns (state, message key). `random32` becomes our next private key if this message brings a new one."""
    state = state._replace(seen=state.seen + 1)
    stored = state.skipped.get((header.key, header.n))
    if stored:
        return state._replace(skipped={k: v for k, v in state.skipped.items() if v is not stored}), stored[0]
    if header.key != state.peer:
        state = _ratchet(_skip(state, header.pn), header.key, random32)
    state = _skip(state, header.n)
    chain, key = chain_step(state.receive)
    return state._replace(receive=chain, nr=state.nr + 1), key


def _ratchet(state, peer, random32):
    root, receive = root_step(state.root, x25519.shared(state.private, peer))
    root, send = root_step(root, x25519.shared(random32, peer))
    return state._replace(private=random32, public=x25519.public(random32), peer=peer, root=root, send=send,
                          receive=receive, pn=state.ns, ns=0, nr=0)


def _skip(state, until):
    """Moves the receiving chain on to number `until`, and keeps the keys in between for late messages."""
    if not state.receive:
        return state
    if until < state.nr:
        raise TooFar("this message's key has already been used or deleted")
    if until > state.nr + MAX_SKIP:
        raise TooFar("too many missing messages")
    chain, new = state.receive, {}
    for n in range(state.nr, until):
        chain, key = chain_step(chain)
        new[state.peer, n] = (key, state.seen)
    if new:
        state = state._replace(receive=chain, nr=until, skipped=forget({**state.skipped, **new}, state.seen))
    return state


def forget(skipped, seen):
    """Applies the two limits. A dict keeps its order, so the oldest keys come first."""
    if len(skipped) > MAX_STORED or next(iter(skipped.values()))[1] < seen - MAX_AGE:
        kept = [(k, v) for k, v in skipped.items() if v[1] >= seen - MAX_AGE]
        skipped = dict(kept[-MAX_STORED:])
    return skipped
