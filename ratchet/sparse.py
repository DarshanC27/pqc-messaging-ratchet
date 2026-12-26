"""The post-quantum side of the message ratchet: the Sparse Post-Quantum Ratchet (Double Ratchet document, section 5).

A KEM ratchet hands out a new secret now and then. Each one is mixed into a root key and starts a new pair of chains, one
for each direction. A message says which epoch's chain it uses. Old chains are closed as section 5.7 suggests: a sending
chain goes when the next one starts, and a receiving chain goes when the first message from a later epoch arrives.
"""
from typing import NamedTuple

from . import braid, wholekey
from .double import MAX_SKIP, TooFar, forget
from .kdf import ZERO, hkdf

INFO = b"PostQuantumLabP06 Sparse Ratchet"
EXCHANGES = {"braid": braid, "wholekey": wholekey}


class PqHeader(NamedTuple):
    msg: braid.Msg  # its epoch is one more than the epoch of the chain that this message uses
    pn: int
    n: int          # number of this message in its chain; the first is 1


class Sparse(NamedTuple):
    exchange: str
    scka: tuple        # state of the KEM ratchet
    alice: bool        # which side this is
    root: bytes
    epoch: int         # newest epoch mixed into the root
    send_epoch: int
    receive_epoch: int
    send: dict         # epoch -> (chain key, messages sent)
    receive: dict      # epoch -> (chain key, messages received or skipped)
    pn: int
    skipped: dict      # (epoch, number) -> (message key, when it was stored)
    seen: int


def init(alice, secret, exchange, cfg):
    out = hkdf(ZERO, secret, INFO + b"Chain Start", 96)
    mine, theirs = (out[32:64], out[64:]) if alice else (out[64:], out[32:64])
    return Sparse(exchange, EXCHANGES[exchange].init(alice, secret, cfg), alice, out[:32], 0, 0, 0,
                  {0: (mine, 0)}, {0: (theirs, 0)}, 0, {}, 0)


def root_step(root, key):
    """Returns the new root and the two chain keys: Alice to Bob, then Bob to Alice."""
    out = hkdf(root, key, INFO + b"Chain Add Epoch", 96)
    return out[:32], out[32:64], out[64:]


def chain_step(chain, n):
    """Returns the next chain key and the key of message `n`."""
    out = hkdf(ZERO, chain, INFO + b"Chain Step" + n.to_bytes(8, "big"), 64)
    return out[:32], out[32:]


def _add_epoch(state, scka, key):
    if key is None:
        return state._replace(scka=scka)
    epoch, secret = key
    assert epoch == state.epoch + 1
    root, to_bob, to_alice = root_step(state.root, secret)
    mine, theirs = (to_bob, to_alice) if state.alice else (to_alice, to_bob)
    return state._replace(scka=scka, root=root, epoch=epoch, send={**state.send, epoch: (mine, 0)},
                          receive={**state.receive, epoch: (theirs, 0)})


def send_key(state, random64):
    """Returns (state, header, message key)."""
    scka, msg, epoch, key = EXCHANGES[state.exchange].send(state.scka, random64)
    state = _add_epoch(state, scka, key)
    if epoch > state.send_epoch:  # everyone knows the new secret now: close the old sending chain
        assert epoch == state.send_epoch + 1
        state = state._replace(pn=state.send[state.send_epoch][1], send_epoch=epoch,
                               send={e: c for e, c in state.send.items() if e >= epoch})
    chain, n = state.send[epoch]
    chain, key = chain_step(chain, n + 1)
    return state._replace(send={**state.send, epoch: (chain, n + 1)}), PqHeader(msg, state.pn, n + 1), key


def receive_key(state, header):
    """Returns (state, message key)."""
    scka, epoch, key = EXCHANGES[state.exchange].receive(state.scka, header.msg)
    state = _add_epoch(state, scka, key)
    state = state._replace(seen=state.seen + 1)
    stored = state.skipped.get((epoch, header.n))
    if stored:
        return state._replace(skipped={k: v for k, v in state.skipped.items() if v is not stored}), stored[0]
    if epoch > state.receive_epoch:  # keep the keys of messages that are still missing, then close the old chain
        assert epoch == state.receive_epoch + 1
        state = _skip(state, state.receive_epoch, header.pn)
        state = state._replace(receive_epoch=epoch, receive={e: c for e, c in state.receive.items() if e >= epoch})
    # The document's loop would also store the key of message n itself and then use the next one. The sender counts from 1
    # and uses key n for message n, so this stops at n - 1.
    state = _skip(state, epoch, header.n - 1)
    chain, n = state.receive[epoch]
    chain, key = chain_step(chain, n + 1)
    return state._replace(receive={**state.receive, epoch: (chain, n + 1)}), key


def _skip(state, epoch, until):
    if epoch not in state.receive:
        raise TooFar("the keys of this epoch are gone")
    chain, done = state.receive[epoch]
    if until < done:
        raise TooFar("this message's key has already been used or deleted")
    if until > done + MAX_SKIP:
        raise TooFar("too many missing messages")
    new = {}
    for n in range(done + 1, until + 1):
        chain, key = chain_step(chain, n)
        new[epoch, n] = (key, state.seen)
    if new:
        state = state._replace(receive={**state.receive, epoch: (chain, until)},
                               skipped=forget({**state.skipped, **new}, state.seen))
    return state
