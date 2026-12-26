"""The KEM ratchet: a state machine that follows the ML-KEM Braid specification (Signal, revision 1, 2025).

One turn of the ratchet is called an epoch. In each epoch one side owns a new ML-KEM key pair and the other side answers
with a ciphertext. Both travel in small pieces, one with each chat message. In the next epoch the roles swap.

Every state is an immutable tuple. `send(state, random64)` and `receive(state, msg)` return the next state. The numbers in
the comments and in TRANSITIONS are the transition numbers of the specification. `docs/states.md` is the same table.
"""
from hmac import compare_digest
from typing import NamedTuple

from . import mlkem_split, standin
from .chunker import Decoder, Encoder, add_chunk, encode, has_message, message, new_decoder, next_chunk
from .kdf import ZERO, hkdf, mac

INFO = b"PostQuantumLabP06_MLKEM768_HMAC-SHA-256"
HEADER, TAG = 64, 32
WHOLE = 1152  # a piece this big holds any of the four fields, so nothing is cut up
KEMS = {"mlkem768": mlkem_split, "standin": standin}

NONE, HDR, EK, EK_CT1_ACK, CT1, CT2 = range(6)  # message types
TYPE_NAMES = ("None", "Hdr", "Ek", "EkCt1Ack", "Ct1", "Ct2")


class BraidError(Exception):
    """A tag or a hash does not match."""


class Msg(NamedTuple):
    epoch: int
    type: int
    index: int = 0
    data: bytes = b""


class Config(NamedTuple):
    kem: str
    piece: int


# ---------------------------------------------------------------- the ratcheted authenticator (section 2.4)

class Auth(NamedTuple):
    root: bytes
    key: bytes


def number(epoch):
    return epoch.to_bytes(8, "big")


def auth_update(auth, epoch, key):
    out = hkdf(auth.root, key, INFO + b":Authenticator Update" + number(epoch), 64)
    return Auth(out[:32], out[32:])


def tag_header(auth, epoch, header):
    return mac(auth.key, INFO + b":ekheader" + number(epoch) + header)


def tag_ciphertext(auth, epoch, ciphertext):
    return mac(auth.key, INFO + b":ciphertext" + number(epoch) + ciphertext)


def output_key(shared, epoch):
    return hkdf(ZERO, shared, INFO + b":SCKA Key" + number(epoch), 32)


# ---------------------------------------------------------------- the eleven states (section 2.5)
# The side that owns the key pair:

class KeysUnsampled(NamedTuple):
    cfg: Config
    epoch: int
    auth: Auth


class KeysSampled(NamedTuple):
    cfg: Config
    epoch: int
    auth: Auth
    dk: bytes
    vector: bytes
    header_out: Encoder


class HeaderSent(NamedTuple):
    cfg: Config
    epoch: int
    auth: Auth
    dk: bytes
    ct1_in: Decoder
    ek_out: Encoder


class Ct1Received(NamedTuple):
    cfg: Config
    epoch: int
    auth: Auth
    dk: bytes
    ct1: bytes
    ek_out: Encoder


class EkSentCt1Received(NamedTuple):
    cfg: Config
    epoch: int
    auth: Auth
    dk: bytes
    ct1: bytes
    ct2_in: Decoder


# The side that answers with a ciphertext:

class NoHeaderReceived(NamedTuple):
    cfg: Config
    epoch: int
    auth: Auth
    header_in: Decoder


class HeaderReceived(NamedTuple):
    cfg: Config
    epoch: int
    auth: Auth
    seed: bytes
    hek: bytes


class Ct1Sampled(NamedTuple):
    cfg: Config
    epoch: int
    auth: Auth
    seed: bytes
    hek: bytes
    secret: bytes
    ct1: bytes
    ct1_out: Encoder
    ek_in: Decoder


class EkReceivedCt1Sampled(NamedTuple):
    cfg: Config
    epoch: int
    auth: Auth
    seed: bytes
    vector: bytes
    secret: bytes
    ct1: bytes
    ct1_out: Encoder


class Ct1Acknowledged(NamedTuple):
    cfg: Config
    epoch: int
    auth: Auth
    seed: bytes
    hek: bytes
    secret: bytes
    ct1: bytes
    ek_in: Decoder


class Ct2Sampled(NamedTuple):
    cfg: Config
    epoch: int
    auth: Auth
    ct2_out: Encoder


TRANSITIONS = (  # number, state, what happens, next state
    (1, KeysUnsampled, "sends: makes a new key pair and sends the first header piece", KeysSampled),
    (2, KeysSampled, "receives the first Ct1 piece, so the header has arrived", HeaderSent),
    (3, HeaderSent, "receives the Ct1 piece that completes ciphertext part 1", Ct1Received),
    (4, Ct1Received, "receives the first Ct2 piece, so the key has arrived", EkSentCt1Received),
    (5, EkSentCt1Received, "receives the Ct2 piece that completes part 2; decapsulates and hands out the new secret",
     NoHeaderReceived),
    (6, NoHeaderReceived, "receives the Hdr piece that completes the header", HeaderReceived),
    (7, HeaderReceived, "sends: makes the new secret and part 1, hands out the secret, sends the first Ct1 piece",
     Ct1Sampled),
    (8, Ct1Sampled, "receives EkCt1Ack while key pieces are still missing", Ct1Acknowledged),
    (9, Ct1Sampled, "receives EkCt1Ack with the last missing key piece; makes part 2", Ct2Sampled),
    (10, Ct1Sampled, "receives Ek with the last missing key piece", EkReceivedCt1Sampled),
    (11, Ct1Acknowledged, "receives EkCt1Ack with the last missing key piece; makes part 2", Ct2Sampled),
    (12, EkReceivedCt1Sampled, "receives EkCt1Ack; makes part 2", Ct2Sampled),
    (13, Ct2Sampled, "receives a message of the next epoch, so part 2 has arrived", KeysUnsampled),
)


def init(owns_first_key, shared_secret, cfg):
    """Section 2.6. Alice owns the first key, so she starts in KeysUnsampled and Bob in NoHeaderReceived."""
    auth = auth_update(Auth(ZERO, b""), 1, shared_secret)
    if owns_first_key:
        return KeysUnsampled(cfg, 1, auth)
    return NoHeaderReceived(cfg, 1, auth, new_decoder(HEADER + TAG, cfg.piece))


# ---------------------------------------------------------------- sending

def send(state, random64):
    """Returns (state, msg, sending epoch, new key or None). A new key is a pair: its epoch and 32 bytes.

    The sending epoch is the newest one whose secret the other side will know once it has this message. In every state of
    the specification that is `msg.epoch - 1`.
    """
    state, msg, key = _SEND[type(state)](state, random64)
    return state, msg, msg.epoch - 1, key


def _nothing(state, _):
    return state, Msg(state.epoch, NONE), None


def _next_piece(field, kind):
    def step(state, _):
        encoder, (index, data) = next_chunk(getattr(state, field))
        return state._replace(**{field: encoder}), Msg(state.epoch, kind, index, data), None
    return step


def _sample_keys(state, random64):  # transition 1
    cfg, epoch, auth = state
    kem = KEMS[cfg.kem]
    dk, seed, vector = kem.keygen(random64)
    header = seed + kem.key_hash(seed, vector)
    encoder, (index, data) = next_chunk(encode(header + tag_header(auth, epoch, header), cfg.piece))
    return KeysSampled(cfg, epoch, auth, dk, vector, encoder), Msg(epoch, HDR, index, data), None


def _sample_ct1(state, random64):  # transition 7
    cfg, epoch, auth, seed, hek = state
    secret, ct1, shared = KEMS[cfg.kem].encaps1(seed, hek, random64[:32])
    key = output_key(shared, epoch)
    encoder, (index, data) = next_chunk(encode(ct1, cfg.piece))
    state = Ct1Sampled(cfg, epoch, auth_update(auth, epoch, key), seed, hek, secret, ct1, encoder,
                       new_decoder(mlkem_split.VECTOR, cfg.piece))
    return state, Msg(epoch, CT1, index, data), (epoch, key)


_SEND = {
    KeysUnsampled: _sample_keys,
    KeysSampled: _next_piece("header_out", HDR),
    HeaderSent: _next_piece("ek_out", EK),
    Ct1Received: _next_piece("ek_out", EK_CT1_ACK),
    EkSentCt1Received: _nothing,
    NoHeaderReceived: _nothing,
    HeaderReceived: _sample_ct1,
    Ct1Sampled: _next_piece("ct1_out", CT1),
    EkReceivedCt1Sampled: _next_piece("ct1_out", CT1),
    Ct1Acknowledged: _nothing,
    Ct2Sampled: _next_piece("ct2_out", CT2),
}


# ---------------------------------------------------------------- receiving

def receive(state, msg):
    """Returns (state, receiving epoch, new key or None). Raises BraidError if a tag or hash is wrong.

    The specification's code returns its own `state.epoch - 1` as the receiving epoch. For a message that arrives late,
    from an epoch that is already over, that differs from the value the sender used. Section 1.1 requires the two to be
    equal, so this code takes it from the message.
    """
    if msg.epoch == state.epoch or (msg.epoch == state.epoch + 1 and type(state) is Ct2Sampled):
        state, key = _RECEIVE[type(state)](state, msg)
        return state, msg.epoch - 1, key
    if msg.epoch > state.epoch:
        raise BraidError("a message from an epoch that can't have started yet")
    return state, msg.epoch - 1, None


def _ignore(state, _):
    return state, None


def _keys_sampled(state, msg):
    if msg.type != CT1:
        return state, None
    cfg, epoch, auth, dk, vector, _ = state
    ct1_in = add_chunk(new_decoder(mlkem_split.CT1, cfg.piece), msg.index, msg.data)
    return _ct1_progress(HeaderSent(cfg, epoch, auth, dk, ct1_in, encode(vector, cfg.piece)))  # transition 2


def _header_sent(state, msg):
    if msg.type != CT1:
        return state, None
    return _ct1_progress(state._replace(ct1_in=add_chunk(state.ct1_in, msg.index, msg.data)))


def _ct1_progress(state):
    """Transition 3 as soon as part 1 is complete. With whole-key pieces that is on the very first Ct1 piece."""
    if not has_message(state.ct1_in):
        return state, None
    return Ct1Received(state.cfg, state.epoch, state.auth, state.dk, message(state.ct1_in), state.ek_out), None


def _ct1_received(state, msg):
    if msg.type != CT2:
        return state, None
    cfg, epoch, auth, dk, ct1, _ = state
    return _ct2_progress(EkSentCt1Received(cfg, epoch, auth, dk, ct1,  # transition 4
                                           add_chunk(new_decoder(mlkem_split.CT2 + TAG, cfg.piece), msg.index, msg.data)))


def _ek_sent(state, msg):
    if msg.type != CT2:
        return state, None
    return _ct2_progress(state._replace(ct2_in=add_chunk(state.ct2_in, msg.index, msg.data)))


def _ct2_progress(state):
    """Transition 5 as soon as part 2 is complete."""
    if not has_message(state.ct2_in):
        return state, None
    cfg, epoch, auth, dk, ct1, ct2_in = state
    both = message(ct2_in)
    ct2, tag = both[:mlkem_split.CT2], both[mlkem_split.CT2:]
    key = output_key(KEMS[cfg.kem].decaps(dk, ct1, ct2), epoch)
    auth = auth_update(auth, epoch, key)
    if not compare_digest(tag, tag_ciphertext(auth, epoch, ct1 + ct2)):
        raise BraidError("the ciphertext's tag is wrong")
    return NoHeaderReceived(cfg, epoch + 1, auth, new_decoder(HEADER + TAG, cfg.piece)), (epoch, key)


def _no_header(state, msg):
    if msg.type != HDR:
        return state, None
    state = state._replace(header_in=add_chunk(state.header_in, msg.index, msg.data))
    if not has_message(state.header_in):
        return state, None
    both = message(state.header_in)
    header, tag = both[:HEADER], both[HEADER:]
    if not compare_digest(tag, tag_header(state.auth, state.epoch, header)):
        raise BraidError("the header's tag is wrong")
    return HeaderReceived(state.cfg, state.epoch, state.auth, header[:32], header[32:]), None  # transition 6


def _checked_vector(state, ek_in):
    vector = message(ek_in)
    if not compare_digest(KEMS[state.cfg.kem].key_hash(state.seed, vector), state.hek):
        raise BraidError("the key does not match the hash in its header")
    return vector


def _make_ct2(state, vector):
    ct2 = KEMS[state.cfg.kem].encaps2(state.secret, state.seed, vector)
    tag = tag_ciphertext(state.auth, state.epoch, state.ct1 + ct2)
    return Ct2Sampled(state.cfg, state.epoch, state.auth, encode(ct2 + tag, state.cfg.piece)), None


def _ct1_sampled(state, msg):
    if msg.type not in (EK, EK_CT1_ACK):
        return state, None
    ek_in = add_chunk(state.ek_in, msg.index, msg.data)
    if has_message(ek_in):
        vector = _checked_vector(state, ek_in)
        if msg.type == EK_CT1_ACK:
            return _make_ct2(state, vector)  # transition 9
        return EkReceivedCt1Sampled(state.cfg, state.epoch, state.auth, state.seed, vector, state.secret, state.ct1,
                                    state.ct1_out), None  # transition 10
    if msg.type == EK_CT1_ACK:
        return Ct1Acknowledged(state.cfg, state.epoch, state.auth, state.seed, state.hek, state.secret, state.ct1,
                               ek_in), None  # transition 8
    return state._replace(ek_in=ek_in), None


def _ek_received(state, msg):
    if msg.type != EK_CT1_ACK:
        return state, None
    return _make_ct2(state, state.vector)  # transition 12


def _ct1_acknowledged(state, msg):
    if msg.type != EK_CT1_ACK:
        return state, None
    state = state._replace(ek_in=add_chunk(state.ek_in, msg.index, msg.data))
    if not has_message(state.ek_in):
        return state, None
    return _make_ct2(state, _checked_vector(state, state.ek_in))  # transition 11


def _ct2_sampled(state, msg):
    if msg.epoch != state.epoch + 1:
        return state, None
    return KeysUnsampled(state.cfg, state.epoch + 1, state.auth), None  # transition 13


_RECEIVE = {
    KeysUnsampled: _ignore,
    KeysSampled: _keys_sampled,
    HeaderSent: _header_sent,
    Ct1Received: _ct1_received,
    EkSentCt1Received: _ek_sent,
    NoHeaderReceived: _no_header,
    HeaderReceived: _ignore,
    Ct1Sampled: _ct1_sampled,
    EkReceivedCt1Sampled: _ek_received,
    Ct1Acknowledged: _ct1_acknowledged,
    Ct2Sampled: _ct2_sampled,
}
