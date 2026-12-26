"""One phone. It takes turns with the other one, more or less: send a message, then wait a moment for an answer.

There is no handshake in this project. Both phones get the same start secret from run.py, made fresh for every run.
At one chosen message the phone writes a full copy of its keys to a file. That is the theft that the checker uses.
"""
import argparse
import base64
import json
import os
import pickle
import socket
import time
from pathlib import Path

from ratchet import triple, wire

LINES = ("Shall we meet at the station?", "The library closes at nine tonight.", "I found your blue umbrella.",
         "Can you bring the chess board?", "The soup recipe needs more garlic.", "My train is seven minutes late.",
         "Saturday morning works for me.", "Please water the tomato plants.")


def line(name, i):
    return f"{name[0].upper()}{i}: {LINES[(i * 5 + len(name)) % len(LINES)]}"


def ask(relay, request):
    for attempt in range(60):  # the relay may still be starting
        try:
            with socket.create_connection(relay, timeout=30) as link:
                link.sendall(json.dumps(request).encode() + b"\n")
                return json.loads(link.makefile().readline())
        except OSError:
            if attempt == 59:
                raise
            time.sleep(0.25)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("name", choices=("alice", "bob"))
    parser.add_argument("--relay", default="10.77.6.10:7100")
    parser.add_argument("--messages", type=int, default=120)
    parser.add_argument("--copy-at", type=int, default=-1, help="write a copy of all keys just before this message")
    parser.add_argument("--kem", default="mlkem768")
    parser.add_argument("--piece", type=int, default=32)
    parser.add_argument("--out", default="/out")
    options = parser.parse_args()
    me, other, out = options.name, {"alice": "bob", "bob": "alice"}[options.name], Path(options.out)
    host, port = options.relay.split(":")
    relay, side = (host, int(port)), 0 if me == "alice" else 1

    secret = bytes.fromhex(os.environ["START_SECRET"])
    both = triple.start(triple.Design("braid", options.piece, options.kem), *(secret[i:i + 32] for i in (0, 32, 64)))
    state, report = both[side], dict(name=me, sent=[], read=[], refused=0, bob_first_key=both[1].ec.public.hex())
    solved = {state.ec.public.hex(): state.ec.private.hex()}
    started = time.time()

    def read(wait):
        nonlocal state
        answer = ask(relay, {"op": "get", "who": me, "wait": wait})
        for data in answer["packets"]:
            try:
                state, text = triple.decrypt(state, wire.decode(base64.b64decode(data)), os.urandom(32))
                report["read"].append(text.decode())
            except (triple.Rejected, ValueError):
                report["refused"] += 1
            solved[state.ec.public.hex()] = state.ec.private.hex()
        return answer["over"]

    for i in range(options.messages):
        if i == options.copy_at:
            (out / f"{me}-copy.pickle").write_bytes(pickle.dumps(state))
            report["copied_before"], report["read_before_copy"] = i, len(report["read"])
        text = line(me, i)
        state, packet = triple.encrypt(state, text.encode(), os.urandom(64))
        ask(relay, {"op": "put", "from": me, "to": other, "data": base64.b64encode(wire.encode(packet)).decode()})
        report["sent"].append(text)
        read(0.4)
    ask(relay, {"op": "done", "who": me})
    while not read(5):
        pass
    read(0)
    report.update(epoch=state.pq.send_epoch, seconds=round(time.time() - started, 1))
    (out / f"{me}.json").write_text(json.dumps(report), encoding="utf-8")
    # A quantum computer could find these from the public keys in the traffic. The checker gets them from here instead.
    (out / f"{me}-x25519.json").write_text(json.dumps(solved), encoding="utf-8")
    print(f"{me}: sent {len(report['sent'])}, read {len(report['read'])}, refused {report['refused']}, epoch {report['epoch']}")


if __name__ == "__main__":
    main()
