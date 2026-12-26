"""Cuts data into small pieces and makes as many spare pieces as needed (a Reed-Solomon code over GF(2^16)).

Data of k pieces is read as columns of 16-bit symbols. Each column fixes one polynomial of degree below k, whose values at
0 .. k-1 are the data itself. Piece number i is every polynomial's value at i. So the first k pieces are the data, cut up,
and every later piece is a spare. Any k different pieces fix the polynomials, and so give the data back.

There are 65,536 different pieces, then the numbers start again. If the data fits in one piece, every piece is the data.
"""
from functools import lru_cache
from typing import NamedTuple

import numpy as np

POLYNOMIAL = 0x1100B  # x^16 + x^12 + x^3 + x + 1; the powers of x are all the non-zero elements
ORDER = 65535


def _tables():
    exp = np.zeros(4 * ORDER + 1, dtype=np.uint16)
    log = np.zeros(ORDER + 1, dtype=np.int32)
    value = 1
    for i in range(ORDER):
        exp[i] = exp[i + ORDER] = value
        log[value] = i
        value <<= 1
        if value >> 16:
            value ^= POLYNOMIAL
    log[0] = 2 * ORDER  # a product with zero lands in the part of `exp` that is all zeros
    return exp, log


EXP, LOG = _tables()


class Encoder(NamedTuple):
    data: bytes
    piece: int
    next: int = 0


class Decoder(NamedTuple):
    size: int
    piece: int
    got: dict  # piece number -> bytes; never changed in place


def pieces_needed(size, piece):
    return -(-size // piece)


def encode(data, piece):
    """Start handing out pieces of `data`. Data that fits in one piece is sent at its own length, without padding."""
    if piece < 2 or piece % 2:
        raise ValueError("the piece size must be an even number of bytes")
    return Encoder(data, min(piece, len(data)))


def next_chunk(encoder):
    """Returns the new encoder and the next piece as (number, bytes)."""
    index = encoder.next
    return encoder._replace(next=(index + 1) & 0xFFFF), (index, chunk(encoder.data, encoder.piece, index))


def chunk(data, piece, index):
    k = pieces_needed(len(data), piece)
    if index < k:
        return data[index * piece:(index + 1) * piece].ljust(piece, b"\0")
    if k == 1:
        return data
    return _combine(_spare_row(k, index), _symbols(data.ljust(k * piece, b"\0"), piece))[0].astype(">u2").tobytes()


def new_decoder(size, piece):
    return Decoder(size, min(piece, size), {})


def add_chunk(decoder, index, data):
    if len(data) != decoder.piece or not 0 <= index <= 0xFFFF:
        raise ValueError("a piece with the wrong size or number")
    if index in decoder.got or has_message(decoder):
        return decoder
    return decoder._replace(got={**decoder.got, index: data})


def has_message(decoder):
    return len(decoder.got) >= pieces_needed(decoder.size, decoder.piece)


def message(decoder):
    """The data, or None while pieces are still missing."""
    if not has_message(decoder):
        return None
    k, got = pieces_needed(decoder.size, decoder.piece), decoder.got
    if k == 1:
        return next(iter(got.values()))
    missing = [i for i in range(k) if i not in got]
    if missing:
        points = np.array(sorted(got)[:k], dtype=np.int32)
        values = _symbols(b"".join(got[i] for i in points.tolist()), decoder.piece)
        found = _combine(_lagrange(points, np.array(missing, dtype=np.int32)), values).astype(">u2")
        got = {**got, **{i: found[row].tobytes() for row, i in enumerate(missing)}}
    return b"".join(got[i] for i in range(k))[:decoder.size]


def _symbols(data, piece):
    return np.frombuffer(data, dtype=">u2").reshape(-1, piece // 2)


def _combine(log_rows, symbols):
    """Matrix product over GF(2^16). `log_rows` holds logarithms, `symbols` plain values."""
    products = EXP[log_rows[:, :, None] + LOG[symbols][None, :, :]]
    return np.bitwise_xor.reduce(products, axis=1)


def _lagrange(points, wanted):
    """Logarithms of the factors that turn values at `points` into values at `wanted` (no point may be in both)."""
    between = LOG[points[:, None] ^ points[None, :]]
    np.fill_diagonal(between, 0)
    to_wanted = LOG[wanted[:, None] ^ points[None, :]]
    return (to_wanted.sum(axis=1, keepdims=True) - to_wanted - between.sum(axis=1)[None, :]) % ORDER


@lru_cache(maxsize=4096)
def _spare_row(k, index):
    return _lagrange(np.arange(k, dtype=np.int32), np.array([index], dtype=np.int32))
