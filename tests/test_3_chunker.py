"""Stage 3: pieces, spare pieces, and putting them back together."""
import itertools
import random
import unittest

from ratchet import chunker
from ratchet.chunker import add_chunk, chunk, encode, message, new_decoder, next_chunk, pieces_needed

FIELDS = {"header": 96, "key": 1152, "part 1": 960, "part 2": 160}


def slow_product(a, b):
    """Multiplication in GF(2^16) bit by bit, without any table."""
    out = 0
    while b:
        out ^= a if b & 1 else 0
        a <<= 1
        a ^= chunker.POLYNOMIAL if a >> 16 else 0
        b >>= 1
    return out


def rebuild(size, piece, chosen, data):
    decoder = new_decoder(size, piece)
    for index in chosen:
        decoder = add_chunk(decoder, index, chunk(data, decoder.piece, index))
    return message(decoder)


class Chunker(unittest.TestCase):
    def test_the_tables_agree_with_slow_multiplication(self):
        rng = random.Random(1)
        pairs = [(rng.randrange(65536), rng.randrange(65536)) for _ in range(5000)] + [(0, 7), (7, 0), (0, 0), (1, 65535)]
        for a, b in pairs:
            self.assertEqual(int(chunker.EXP[chunker.LOG[a] + chunker.LOG[b]]), slow_product(a, b))
        self.assertEqual(len(set(chunker.EXP[:chunker.ORDER].tolist())), chunker.ORDER)

    def test_piece_counts(self):
        counts = {piece: [pieces_needed(size, piece) for size in FIELDS.values()] for piece in (32, 64, 128, 1152)}
        self.assertEqual(counts, {32: [3, 36, 30, 5],  # the numbers in section 3.4 of the document
                                  64: [2, 18, 15, 3], 128: [1, 9, 8, 2], 1152: [1, 1, 1, 1]})

    def test_every_set_of_three_header_pieces_is_enough(self):
        data = random.Random(2).randbytes(96)
        sets = list(itertools.combinations(range(14), 3))
        for chosen in sets:
            self.assertEqual(rebuild(96, 32, chosen, data), data)
        self.assertEqual(len(sets), 364)

    def test_random_sufficient_sets_rebuild_every_field(self):
        rng = random.Random(3)
        for size, piece in itertools.product(FIELDS.values(), (32, 64, 128)):
            for _ in range(60):
                data, k = rng.randbytes(size), pieces_needed(size, piece)
                chosen = rng.sample(range(rng.choice((k + 2, 3 * k + 3, 65536))), k)
                self.assertEqual(rebuild(size, piece, chosen, data), data)

    def test_spare_pieces_alone_are_enough(self):
        data = random.Random(4).randbytes(1152)
        self.assertEqual(rebuild(1152, 32, range(36, 72), data), data)

    def test_one_piece_too_few_is_not_enough(self):
        data = random.Random(5).randbytes(1152)
        decoder = new_decoder(1152, 32)
        for index in list(range(100, 135)) * 3:  # 35 different pieces, each three times
            decoder = add_chunk(decoder, index, chunk(data, 32, index))
        self.assertIsNone(message(decoder))
        self.assertEqual(message(add_chunk(decoder, 0, chunk(data, 32, 0))), data)

    def test_a_changed_piece_changes_the_result(self):
        """The code repairs losses, not lies. Noticing a changed piece is the work of the tags (test_4 and test_5)."""
        data = random.Random(6).randbytes(960)
        decoder = new_decoder(960, 32)
        for index in range(1, 31):
            piece = chunk(data, 32, index)
            decoder = add_chunk(decoder, index, piece if index != 9 else bytes((piece[0] ^ 1,)) + piece[1:])
        self.assertNotEqual(message(decoder), data)

    def test_piece_numbers_start_again_after_65536(self):
        encoder = encode(bytes(96), 32)._replace(next=65535)
        encoder, (index, _) = next_chunk(encoder)
        self.assertEqual((index, next_chunk(encoder)[1][0]), (65535, 0))

    def test_wrong_sizes_are_refused(self):
        decoder = new_decoder(96, 32)
        for index, data in ((0, b"short"), (65536, bytes(32)), (-1, bytes(32))):
            with self.assertRaises(ValueError):
                add_chunk(decoder, index, data)


if __name__ == "__main__":
    unittest.main()
