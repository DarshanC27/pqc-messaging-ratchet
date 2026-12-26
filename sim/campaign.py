"""The long runs. Each one is cut into small jobs, and every finished job is saved at once, so a run can be continued.

  python -m sim.campaign NAME [--quick] [--out FOLDER] [--workers N]

  kem     the split ML-KEM-768 against the `cryptography` package
  soak    random conversations: do both sides always agree, and does none get stuck?
  real    the same with real ML-KEM-768 in place of the fast stand-in
  grid    chat pattern x message loss x design, with thefts at random moments
  delay   late messages and wrong order
  same    a few of the grid's conversations again with real ML-KEM-768: the results must be identical
"""
import argparse
import json
import math
import multiprocessing
import random
import time
from pathlib import Path

from ratchet import braid, mlkem_split, wire
from ratchet.chunker import pieces_needed
from ratchet.triple import Design

from .chat import PATTERNS
from .conversation import Conversation
from .exposure import Recording, Thief, predict

WHOLE = braid.WHOLE
DESIGNS = {
    "classical": Design(None),
    "every50": Design("wholekey", 0, "standin"),
    "pieces32": Design("braid", 32, "standin"),
    "pieces64": Design("braid", 64, "standin"),
    "pieces128": Design("braid", 128, "standin"),
    "whole": Design("braid", WHOLE, "standin"),
}
GRID_PATTERNS, LOSSES = ("turns", "ninety", "bursts", "day_off"), (0, 0.05, 0.2, 0.5)
DELAYS = (0, 2, 10, 50)


# ---------------------------------------------------------------- the split ML-KEM against a standard library

def kem_job(job):
    from cryptography.hazmat.primitives.asymmetric.mlkem import MLKEM768PrivateKey
    chunk, count = job
    rng = random.Random(f"kem/{chunk}")
    out = dict(trials=count, keys_equal=0, they_open_ours=0, we_open_theirs=0, damaged_equal=0, literal_hash_equal=0)
    for _ in range(count):
        seed64, m = rng.randbytes(64), rng.randbytes(32)
        library = MLKEM768PrivateKey.from_seed_bytes(seed64)
        dk, seed, vector = mlkem_split.keygen(seed64)
        out["keys_equal"] += library.public_key().public_bytes_raw() == vector + seed
        secret, ct1, ours = mlkem_split.encaps1(seed, mlkem_split.key_hash(seed, vector), m)
        ct2 = mlkem_split.encaps2(secret, seed, vector)
        out["they_open_ours"] += library.decapsulate(ct1 + ct2) == ours
        theirs, ct = library.public_key().encapsulate()
        out["we_open_theirs"] += mlkem_split.decaps(dk, ct[:960], ct[960:]) == theirs
        at = rng.randrange(len(ct))
        ct = ct[:at] + bytes((ct[at] ^ 1 << rng.randrange(8),)) + ct[at + 1:]  # a damaged ciphertext: both must refuse alike
        damaged = mlkem_split.decaps(dk, ct[:960], ct[960:])
        out["damaged_equal"] += damaged == library.decapsulate(ct) != theirs
    return out


# ---------------------------------------------------------------- random conversations

def soak_job(job):
    kem, chunk, count = job
    out = dict(conversations=count, messages=0, read=0, epochs=0, wrong_text=0, refused=0, different_keys=0, stuck=0,
               altered=0, altered_missed=0, slowest_finish=0, by_piece={}, moves={}, bad_seeds=[])
    for number in range(count):
        seed = f"soak/{chunk}/{number}"
        rng = random.Random(seed)
        piece = rng.choice((32, 64, 128, WHOLE))
        c = Conversation(Design("braid", piece, kem), rng.choice(tuple(PATTERNS)), rng.choice((0, rng.uniform(0, 0.5))),
                         rng.choice((0, 1, 5, 20)), seed, alter=rng.choice((0, 0, 0, 0.05)))
        c.run(round(math.exp(rng.uniform(math.log(4), math.log(64)))))  # 4 to 64 messages, short ones more often
        c.calm_down()
        start, clock = c.epoch(), c.clock
        limit = 2 * sum(pieces_needed(size, piece) for size in (96, 1152, 160)) + 8  # one whole exchange, taking turns
        while c.epoch() == start and c.clock - clock < limit:
            c.send_next()
        c.deliver_due(everything=True)
        stuck = c.epoch() == start
        out["messages"] += c.clock
        out["read"] += sum(a is not None for a in c.arrived)
        out["epochs"] += c.epoch()
        out["wrong_text"] += len(c.garbled)
        out["refused"] += len(c.rejected)
        out["different_keys"] += not c.same_keys()
        out["stuck"] += stuck
        out["altered"] += c.caught + c.missed
        out["altered_missed"] += c.missed
        out["slowest_finish"] = max(out["slowest_finish"], c.clock - clock)
        out["by_piece"][str(piece)] = out["by_piece"].get(str(piece), 0) + 1
        for move, times in c.moves.items():
            key = f"{move[1]} {move[0]} -> {move[2]}"
            out["moves"][key] = out["moves"].get(key, 0) + times
        if c.garbled or c.rejected or c.missed or stuck or not c.same_keys():
            out["bad_seeds"].append(seed)
    return out


# ---------------------------------------------------------------- thefts

def theft_job(job):
    """One conversation with thefts at random moments. Both phones are copied each time."""
    name, pattern, loss, delay, number, span, thefts, kem = job
    design = DESIGNS[name]
    if design.exchange:
        design = design._replace(kem=kem)
    seed = f"{pattern}/{loss}/{delay}/{number}"  # the design is left out, so every design meets the same losses
    warm = 100
    moments = sorted(random.Random(f"{seed}/thefts").sample(range(warm, warm + span), thefts))
    c = Conversation(design, pattern, loss, delay, seed, thefts=moments)
    c.run(warm + span)
    if design.exchange:  # go on until both sides use a secret that is newer than the last theft, plus a little
        while c.clock < warm + span + 8000 and not all(
                any(when >= moments[-1] and epoch <= c.epoch() for when, epoch in c.new_pq[side][-4:]) for side in (0, 1)):
            c.send_next()
        c.run(20)
    else:
        c.run(300)
    c.deliver_due(everything=True)
    recording = Recording(c.senders, c.packets, c.first_bob_key)
    rows, checked, disagree, past = [], 0, 0, 0
    for when, victim, state in c.stolen:
        row = [when, victim]
        for quantum in (False, True):
            thief = Thief(state, victim, recording, c.private.__getitem__ if quantum else None)
            texts = [thief.read(i) for i in range(when, c.clock)]
            readable = [text is not None for text in texts]
            disagree += readable != predict(c, victim, when, quantum)
            disagree += any(text is not None and text != c.texts[when + i] for i, text in enumerate(texts))
            checked += len(texts)
            count = sum(readable)
            last = c.clock - when - readable[::-1].index(True) if count else 0
            row += [count, last, int(count == len(texts))]
        # Messages from before the copy, tried by the stronger thief.
        early = [i for i in range(when) if thief.read(i) is not None]
        checked += when
        done = [i for i in early if c.senders[i] == victim or (c.arrived[i] is not None and c.arrived[i] <= when)]
        past += len(done)
        row.append(len(early) - len(done))
        rows.append(row)
    extra = [len(wire.header(p.ec, p.pq)) - len(wire.header(p.ec, None)) for p in c.packets]
    return dict(messages=c.clock, epochs=c.epoch() if design.exchange else None, extra_bytes=sum(extra), extra_max=max(extra),
                wrong_text=len(c.garbled), refused=len(c.rejected), checked=checked, disagree=disagree, past_readable=past,
                thefts=rows)


# ---------------------------------------------------------------- the list of jobs

def jobs(name, quick):
    if name == "kem":
        return kem_job, [(chunk, 20 if quick else 50) for chunk in range(5 if quick else 200)]
    if name == "soak":
        return soak_job, [("standin", chunk, 50 if quick else 250) for chunk in range(10 if quick else 400)]
    if name == "real":
        return soak_job, [("mlkem768", chunk, 10 if quick else 25) for chunk in range(4 if quick else 80)]
    span, thefts = (300, 6) if quick else (1500, 32)
    if name == "grid":
        return theft_job, [(design, pattern, loss, 0, number, span, thefts, "standin")
                           for number in range(1 if quick else 8) for pattern in GRID_PATTERNS for loss in LOSSES
                           for design in DESIGNS]
    if name == "delay":
        return theft_job, [("pieces32", "coin", 0, delay, number, span, thefts, "standin")
                           for number in range(1 if quick else 8) for delay in DELAYS]
    if name == "same":
        return theft_job, [(design, pattern, 0.05, 0, 0, span, thefts, "mlkem768")
                           for pattern in GRID_PATTERNS for design in ("every50", "pieces32", "pieces128")]
    raise SystemExit(__doc__)


def _run(task):
    work, key, job = task
    began = time.process_time()
    return dict(job=key, **work(job), cpu_seconds=round(time.process_time() - began, 2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--out", default="results")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--minutes", type=float, default=1e9, help="stop after this long; run again to continue")
    options = parser.parse_args()
    work, todo = jobs(options.name, options.quick)
    path = Path(options.out) / f"{options.name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if path.exists():
        done = {json.dumps(json.loads(line)["job"]) for line in path.read_text().splitlines()}
    tasks = [(work, list(job), job) for job in todo if json.dumps(list(job)) not in done]
    print(f"{options.name}: {len(todo)} jobs, {len(todo) - len(tasks)} already saved", flush=True)
    began = shown = time.time()
    with multiprocessing.Pool(options.workers) as pool, open(path, "a", encoding="utf-8", newline="\n") as file:
        for count, result in enumerate(pool.imap_unordered(_run, tasks), 1):
            file.write(json.dumps(result, separators=(",", ":")) + "\n")
            file.flush()
            if time.time() - shown > 20 or count == len(tasks):
                shown = time.time()
                print(f"  {count}/{len(tasks)} jobs, {shown - began:.0f} s", flush=True)
            if time.time() - began > options.minutes * 60 and count < len(tasks):
                print("  time is up: run it again to continue", flush=True)
                pool.terminate()
                raise SystemExit(3)


if __name__ == "__main__":
    main()
