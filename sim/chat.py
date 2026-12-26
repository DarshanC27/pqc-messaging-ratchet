"""Chat scripts: who sends the next message. Each one goes on for ever and yields (sender, is Bob's phone on)."""
ALICE, BOB = 0, 1


def turns(rng):
    """Strictly one message each."""
    while True:
        yield ALICE, True
        yield BOB, True


def ninety(rng):
    """Alice sends 90% of the messages."""
    while True:
        yield (ALICE if rng.random() < 0.9 else BOB), True


def bursts(rng):
    """One side sends 1 to 20 messages in a row, then the other does."""
    who = ALICE
    while True:
        for _ in range(rng.randint(1, 20)):
            yield who, True
        who = 1 - who


def day_off(rng):
    """A day of 100 messages in turns, then a day with Bob's phone off. Alice sends 50 messages that wait for him."""
    while True:
        for i in range(100):
            yield i % 2, True
        for _ in range(50):
            yield ALICE, False


def coin(rng):
    """Every message comes from a random side."""
    while True:
        yield rng.randrange(2), True


PATTERNS = {"turns": turns, "ninety": ninety, "bursts": bursts, "day_off": day_off, "coin": coin}
