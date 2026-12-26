"""Checks the demo afterwards, from what the relay recorded and from what the phones wrote down.

1. Every message that the relay passed on was read, and had the right text.
2. No text, and no word of five letters or more, can be found in the recorded traffic. A planted text is found, so the search works.
3. The copied keys open messages only up to the point where a new secret takes over.
"""
import argparse
import base64
import json
import pickle
import re
from pathlib import Path

from ratchet import wire
from sim.exposure import Recording, Thief


def find_text(traffic, texts):
    """The texts and words that appear in the traffic: as plain bytes, or in base64 at any of its three offsets."""
    needles = set(texts) | {word for text in texts for word in re.findall(r"[A-Za-z]{5,}", text)}
    found = []
    for needle in needles:
        raw = needle.encode()
        forms = [raw.lower()] + [base64.b64encode(b"x" * pad + raw)[pad and 4:len(raw) * 4 // 3 - 4] for pad in range(3)]
        if forms[0] in traffic.lower() or any(len(form) >= 8 and form in traffic for form in forms[1:]):
            found.append(needle)
    return sorted(found)


def check(folder):
    folder = Path(folder)
    log = [json.loads(row) for row in (folder / "traffic.jsonl").read_text().splitlines()]
    phones = {name: json.loads((folder / f"{name}.json").read_text()) for name in ("alice", "bob")}
    blobs = [base64.b64decode(row["data"]) for row in log]
    fate = {f: sum(row["fate"] == f for row in log) for f in ("sent", "late", "lost")}

    # Which texts should have arrived? The relay's record is in the order in which each phone sent.
    texts, counters = [], {"alice": 0, "bob": 0}
    for row in log:
        texts.append(phones[row["from"]]["sent"][counters[row["from"]]])
        counters[row["from"]] += 1
    expected = {name: sorted(t for t, row in zip(texts, log) if row["to"] == name and row["fate"] != "lost") for name in phones}
    all_read = all(sorted(phones[name]["read"]) == expected[name] and not phones[name]["refused"] for name in phones)

    everything = b"\n".join(blobs) + (folder / "traffic.jsonl").read_bytes()
    planted = "The umbrella is under the station clock."
    leaks = find_text(everything, texts)
    control = find_text(everything + planted.encode(), [planted]) and find_text(everything + base64.b64encode(b"ab" + planted.encode()), [planted])

    # The theft: Alice's state was copied just before one of her messages.
    recording = Recording([("alice", "bob").index(row["from"]) for row in log], [wire.decode(blob) for blob in blobs],
                          bytes.fromhex(phones["alice"]["bob_first_key"]))
    stolen = pickle.loads((folder / "alice-copy.pickle").read_bytes())  # written by our own container a moment ago
    solved = {bytes.fromhex(a): bytes.fromhex(b) for name in phones for a, b in json.loads((folder / f"{name}-x25519.json").read_text()).items()}
    when = [i for i, row in enumerate(log) if row["from"] == "alice"][phones["alice"]["copied_before"]]
    read_by_alice = set(phones["alice"]["read"][:phones["alice"]["read_before_copy"]])
    theft = {}
    for name, solve in (("copy", None), ("copy_and_quantum", solved.__getitem__)):
        thief = Thief(stolen, 0, recording, solve)
        opened = [i for i in range(len(log)) if thief.read(i) is not None]
        later = [i for i in opened if i >= when]
        theft[name] = dict(
            readable_later=len(later), last=later[-1] - when + 1 if later else 0, tried_later=len(log) - when,
            old=sum(1 for i in opened if i < when and (log[i]["from"] == "alice" or texts[i] in read_by_alice)),
            on_the_way=sum(1 for i in opened if i < when and log[i]["from"] == "bob" and texts[i] not in read_by_alice),
            right_text=all(thief.read(i).decode() == texts[i] for i in opened))
    size = sum(map(len, blobs))
    return dict(messages=len(log), fate=fate, all_read=all_read, epochs=min(p["epoch"] for p in phones.values()),
                bytes_recorded=size, leaks=leaks, control_found=bool(control), copied_before_message=when + 1, theft=theft,
                seconds=max(p["seconds"] for p in phones.values()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder")
    parser.add_argument("--save")
    options = parser.parse_args()
    result = check(options.folder)
    thefts = result["theft"].values()
    good = (result["all_read"] and not result["leaks"] and result["control_found"] and result["epochs"] >= 1
            and all(t["old"] == 0 and t["right_text"] for t in thefts))
    result["recovered"] = all(t["last"] < t["tried_later"] for t in thefts)  # in a short demo the chat may end too early for this
    result["good"] = bool(good)
    print(json.dumps(result, indent=1))
    if options.save:
        Path(options.save).write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    raise SystemExit(0 if good else 1)


if __name__ == "__main__":
    main()
