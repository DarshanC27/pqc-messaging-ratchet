"""Writes docs/states.md, the table of all states and transitions, from the code itself: python tools/states.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ratchet import braid as b  # noqa: E402

SENDS = {b.KeysUnsampled: "Hdr, piece 0 (makes the key pair)", b.KeysSampled: "Hdr, next piece", b.HeaderSent: "Ek, next piece",
         b.Ct1Received: "EkCt1Ack, next piece", b.EkSentCt1Received: "nothing", b.NoHeaderReceived: "nothing",
         b.HeaderReceived: "Ct1, piece 0 (makes the secret and part 1)", b.Ct1Sampled: "Ct1, next piece",
         b.EkReceivedCt1Sampled: "Ct1, next piece", b.Ct1Acknowledged: "nothing", b.Ct2Sampled: "Ct2, next piece"}
OWNER = (b.KeysUnsampled, b.KeysSampled, b.HeaderSent, b.Ct1Received, b.EkSentCt1Received)
SECRET = {"dk": "private ML-KEM key", "secret": "encapsulation secret", "auth": "authenticator keys"}


def text():
    lines = ["# States and transitions of the KEM ratchet", "",
             "This file is made from `ratchet/braid.py` by `python tools/states.py`. A test checks that both agree. The names and the",
             "numbers are those of the [ML-KEM Braid specification](https://signal.org/docs/specifications/mlkembraid/), section 2.5.", "",
             "In every epoch one side owns the key pair and the other answers. After transition 5 the owner becomes the answering side",
             "of the next epoch. After transition 13 the answering side becomes the owner.", "", "## States", "",
             "| State | Side | Sends with each message | Private material it holds |", "|---|---|---|---|"]
    for state in SENDS:
        held = ", ".join(words for field, words in SECRET.items() if field in state._fields)
        lines.append(f"| {state.__name__} | {'owner of the key' if state in OWNER else 'answers'} | {SENDS[state]} | {held} |")
    lines += ["", "## Transitions", "", "| Number | In state | What happens | Next state |", "|---|---|---|---|"]
    lines += [f"| {n} | {a.__name__} | {what} | {z.__name__} |" for n, a, what, z in b.TRANSITIONS]
    lines += ["", "Anything else leaves the state as it is, apart from collecting a piece. A message of an older epoch is ignored by the KEM",
              "ratchet, though its text can still be read. A message of an epoch that can't have started yet is refused.", "",
              "If a whole field fits in one piece (the \"whole key\" design, 1,152 bytes a piece), transitions 2 and 3 happen on the same",
              "message, and so do 4 and 5.", "",
              "## What if the next message never comes?", "",
              "| Waiting for | What the other side does meanwhile |", "|---|---|",
              "| the header (NoHeaderReceived) | sends header pieces with every message, new spare ones each time |",
              "| a first Ct1 piece (KeysSampled) | sends Ct1 pieces with every message until it sees EkCt1Ack |",
              "| the rest of Ct1 (HeaderSent) | the same |",
              "| the key (Ct1Sampled, Ct1Acknowledged) | sends key pieces with every message until it sees a Ct2 piece |",
              "| EkCt1Ack (EkReceivedCt1Sampled) | says EkCt1Ack with every message until it sees a Ct2 piece |",
              "| Ct2 (Ct1Received, EkSentCt1Received) | sends Ct2 pieces with every message until it sees the next epoch |",
              "| the next epoch (Ct2Sampled) | shows the new epoch in every message |", "",
              "So no single message matters. Any new message that arrives moves the exchange on, and nothing waits for one that was lost."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    path = Path(__file__).resolve().parent.parent / "docs/states.md"
    path.write_text(text(), encoding="utf-8", newline="\n")
    print(path.name, "written")
