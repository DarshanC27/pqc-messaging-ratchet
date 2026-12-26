"""A packet as bytes. Numbers use one byte for each seven bits, so small ones cost one byte.

  1 byte   what follows: 0x80 if there is a post-quantum part, plus the type of its data
  32       X25519 public key
  1 to 3   length of the previous chain, then the message's number in this chain
  ------   the post-quantum part
  1 to 3   epoch, then length of the previous chain, then the message's number in this chain
  2        piece number          (only if there is a piece)
  1 to 2   length of the piece   (only if there is a piece)
  ...      the piece
  ------   the encrypted text, including its 16-byte tag
"""
from . import double
from .braid import NONE, Msg

PQ = 0x80


def _number(n):
    if n < 0x80:
        return bytes((n,))
    out = bytearray()
    while n > 0x7F:
        out.append(n & 0x7F | 0x80)
        n >>= 7
    out.append(n)
    return bytes(out)


def header(ec, pq):
    """Everything in front of the encrypted text. The text's tag covers all of it, so no byte can be changed unseen."""
    start = ec.key + _number(ec.pn) + _number(ec.n)
    if pq is None:
        return b"\0" + start
    msg = pq.msg
    out = bytes((PQ | msg.type,)) + start + _number(msg.epoch) + _number(pq.pn) + _number(pq.n)
    if msg.type == NONE:
        return out
    return out + msg.index.to_bytes(2, "big") + _number(len(msg.data)) + msg.data


def encode(packet):
    return header(packet.ec, packet.pq) + packet.body


def decode(data):
    """The packet in these bytes. Raises ValueError if they aren't one."""
    from .sparse import PqHeader
    from .triple import Packet
    kind, at = _take(data, 0, 1)
    key, at = _take(data, at, 32)
    pn, at = _read(data, at)
    n, at = _read(data, at)
    pq = None
    if kind[0] & PQ:
        epoch, at = _read(data, at)
        pq_pn, at = _read(data, at)
        pq_n, at = _read(data, at)
        index, piece = 0, b""
        if kind[0] != PQ | NONE:
            index, at = _take(data, at, 2)
            index = int.from_bytes(index, "big")
            size, at = _read(data, at)
            piece, at = _take(data, at, size)
        if not epoch:
            raise ValueError("epochs start at 1")
        pq = PqHeader(Msg(epoch, kind[0] & 0x7F, index, piece), pq_pn, pq_n)
    elif kind[0]:
        raise ValueError("unknown kind of packet")
    return Packet(double.Header(key, pn, n), pq, data[at:])


def _take(data, at, size):
    if at + size > len(data):
        raise ValueError("the packet is too short")
    return data[at:at + size], at + size


def _read(data, at):
    value = shift = 0
    while True:
        byte, at = _take(data, at, 1)
        value |= (byte[0] & 0x7F) << shift
        if byte[0] < 0x80:
            if shift and not byte[0]:
                raise ValueError("a number with useless bytes")
            return value, at
        shift += 7
        if shift > 63:
            raise ValueError("a number that is too long")
