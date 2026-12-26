"""The comparison design: a whole ML-KEM-768 key in one message, about once every 50 messages.

It has the same functions as `braid` and the same authenticator, so `sparse` can run on either. The owner of an epoch waits
until 50 messages have passed since the last exchange began, then attaches its whole key to a message. The other side
attaches the whole ciphertext to its next one. After each side has heard from the other without getting an answer, it
attaches its part once more, so a lost message can't block the exchange.
"""
from hmac import compare_digest
from typing import NamedTuple

from .braid import KEMS, NONE, TAG, ZERO, Auth, BraidError, Config, Msg, auth_update, output_key, tag_ciphertext, tag_header

INTERVAL = 50
KEY, CIPHERTEXT = 6, 7  # message types; 0 to 5 belong to the Braid


class Waiting(NamedTuple):
    """Owner of the epoch, key not made yet. `count` is the number of messages since the last exchange began."""
    cfg: Config
    epoch: int
    auth: Auth
    count: int


class KeySent(NamedTuple):
    cfg: Config
    epoch: int
    auth: Auth
    count: int
    dk: bytes
    key: bytes
    attach: bool


class Listening(NamedTuple):
    """The other side, before the key arrives."""
    cfg: Config
    epoch: int
    auth: Auth
    count: int


class KeyReceived(NamedTuple):
    cfg: Config
    epoch: int
    auth: Auth
    key: bytes


class CiphertextSent(NamedTuple):
    cfg: Config
    epoch: int
    auth: Auth
    count: int
    ciphertext: bytes
    attach: bool


def init(owns_first_key, shared_secret, cfg):
    auth = auth_update(Auth(ZERO, b""), 1, shared_secret)
    return (Waiting if owns_first_key else Listening)(cfg, 1, auth, 0)


def send(state, random64):
    kind, epoch, key = type(state), state.epoch, None
    if kind is KeyReceived:
        cfg, epoch, auth, ek = state
        kem, seed, vector = KEMS[cfg.kem], ek[:32], ek[32:]
        secret, ct1, shared = kem.encaps1(seed, kem.key_hash(seed, vector), random64[:32])
        ciphertext = ct1 + kem.encaps2(secret, seed, vector)
        key = (epoch, output_key(shared, epoch))
        auth = auth_update(auth, epoch, key[1])
        state = CiphertextSent(cfg, epoch, auth, 0, ciphertext + tag_ciphertext(auth, epoch, ciphertext), True)
    elif kind is Waiting and state.count >= INTERVAL:
        dk, seed, vector = KEMS[state.cfg.kem].keygen(random64)
        ek = seed + vector
        state = KeySent(state.cfg, epoch, state.auth, 0, dk, ek + tag_header(state.auth, epoch, ek), True)
    msg = Msg(epoch, NONE)
    if type(state) is KeySent and state.attach:
        state, msg = state._replace(attach=False), Msg(epoch, KEY, 0, state.key)
    elif type(state) is CiphertextSent and state.attach:
        state, msg = state._replace(attach=False), Msg(epoch, CIPHERTEXT, 0, state.ciphertext)
    return state._replace(count=state.count + 1), msg, epoch - 1, key


def receive(state, msg):
    if msg.epoch > state.epoch + 1 or (msg.epoch == state.epoch + 1 and type(state) is not CiphertextSent):
        raise BraidError("a message from an epoch that can't have started yet")
    if type(state) is not KeyReceived:
        state = state._replace(count=state.count + 1)
    if msg.epoch < state.epoch:
        return state, msg.epoch - 1, None
    kind, key = type(state), None
    if msg.epoch == state.epoch + 1:
        state = Waiting(state.cfg, state.epoch + 1, state.auth, state.count)
    elif kind is Listening and msg.type == KEY:
        ek, tag = msg.data[:-TAG], msg.data[-TAG:]
        if not compare_digest(tag, tag_header(state.auth, state.epoch, ek)):
            raise BraidError("the key's tag is wrong")
        state = KeyReceived(state.cfg, state.epoch, state.auth, ek)
    elif kind is KeySent and msg.type == CIPHERTEXT:
        ciphertext, tag = msg.data[:-TAG], msg.data[-TAG:]
        kem = KEMS[state.cfg.kem]
        key = (state.epoch, output_key(kem.decaps(state.dk, ciphertext[:kem.CT1], ciphertext[kem.CT1:]), state.epoch))
        auth = auth_update(state.auth, state.epoch, key[1])
        if not compare_digest(tag, tag_ciphertext(auth, state.epoch, ciphertext)):
            raise BraidError("the ciphertext's tag is wrong")
        state = Listening(state.cfg, state.epoch + 1, auth, state.count)
    elif kind in (KeySent, CiphertextSent):
        state = state._replace(attach=True)  # heard from the other side, but it has not got our part yet
    return state, msg.epoch - 1, key
