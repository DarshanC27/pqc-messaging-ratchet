"""Rebuilds the pages, the pictures, project.json and the tables in README.md and REPORT.md from the saved runs.

  python tools/report.py                             from results/ into the project
  python tools/report.py --results DIR --out DIR     only the two pages, for a small trial run
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import architecture  # noqa: E402
import states  # noqa: E402
import story  # noqa: E402
from analyse import DESIGNS, LOSSES, PATTERNS, summarise  # noqa: E402
from pagekit import bars, grid, lines, num, page, section, table, tiles  # noqa: E402

TITLE = "A post-quantum messaging ratchet, and how fast it recovers from a key theft"
QUESTION = ("After a one-time copy of one side's keys, how many later messages are readable, and how does that depend on chat pattern, "
            "message loss and piece size?")
PQ = [d for d in DESIGNS if d != "classical"]  # the designs that recover from a thief with a quantum computer
SHORT = {"every50": "Whole key every 50", "pieces32": "32-byte pieces", "pieces64": "64-byte pieces", "pieces128": "128-byte pieces",
         "whole": "Whole key every message"}
percent = lambda loss: f"{loss:.0%}"


def whole_number(value):
    return int(value + 0.5)  # half values are rounded up


def n(value):
    return num(whole_number(value))


def both(cell):
    return f"{n(cell['median'])} ({n(cell['worst'])})"


class Facts:
    """The sentences and tables that more than one file needs."""

    def __init__(self, s):
        self.s, self.at = s, lambda design, pattern="turns", loss=0: s["grid"][f"{design}/{pattern}/{loss}"]
        p32, p128, whole, fifty, slow = self.at("pieces32"), self.at("pieces128"), self.at("whole"), self.at("every50"), self.at("pieces32", "ninety")
        later = lambda c: c["later"]
        self.thefts = s["checker"]["thefts"]
        self.group = f"{p32['conversations']} conversations"
        self.spread = ("Thefts within one conversation are related, so small differences between entries mean nothing. For 32-byte pieces, taking turns without losses, "
                       f"the medians of the single conversations lie between {n(later(p32)['lowest_conversation'])} and {n(later(p32)['highest_conversation'])}. When one side sends 90%, "
                       f"they lie between {n(later(slow)['lowest_conversation'])} and {n(later(slow)['highest_conversation'])}.")
        self.answer = (
            f"With 32-byte pieces, two people who take turns and no losses, a thief who copied one phone's keys, recorded all traffic and later "
            f"gets a quantum computer can read a median of {n(later(p32)['median'])} later messages ({n(later(p32)['worst'])} or more in the worst 5% of thefts). "
            f"It is {n(later(p128)['median'])} with 128-byte pieces, and {n(later(slow)['median'])} with 32-byte pieces if one side sends 90% of the messages. "
            f"No message that the copied phone had already sent or read was readable in any of {num(self.thefts)} simulated thefts.")
        self.found = [
            f"**Smaller pieces mean a longer wait.** Taking turns, without losses, the copied keys opened a median of {n(later(p32)['median'])} later messages with "
            f"32-byte pieces, {n(later(self.at('pieces64'))['median'])} with 64-byte pieces, {n(later(p128)['median'])} with 128-byte pieces and {n(later(whole)['median'])} with the "
            f"whole key in every message. The pieces add {num(p32['extra'], 0)}, {num(self.at('pieces64')['extra'], 0)}, {num(p128['extra'], 0)} and {num(whole['extra'], 0)} bytes to an average message.",
            f"**The chat pattern matters as much as the piece size.** If one side sends 90% of the messages, 32-byte pieces leave {n(later(slow)['median'])} later messages "
            f"readable instead of {n(later(p32)['median'])}. Losing half of all messages makes it {n(later(self.at('pieces32', loss=0.5))['median'])}.",
            f"**Pieces keep every message small, and recover more slowly.** Sending the whole key once every 50 messages recovered after a median of "
            f"{n(later(fifty)['median'])} messages at {num(fifty['extra'], 0)} bytes per message on average, but single messages grew by up to {num(fifty['extra_max'])} bytes. "
            f"With 32-byte pieces no message grew by more than {num(p32['extra_max'])} bytes.",
            f"**X25519 alone never recovers from this thief.** In all {num(self.never)} thefts without ML-KEM, every later message stayed readable. "
            f"A thief without a quantum computer was shut out after a median of {n(self.at('pieces32')['today']['median'])} messages when both sides take turns.",
        ]

    @property
    def never(self):
        return sum(c["later"]["never"] for k, c in self.s["grid"].items() if k.startswith("classical/"))

    def big_table(self, thief="later"):
        head = ["Chat pattern", "Lost", *(SHORT[d] for d in PQ)]
        return head, [[PATTERNS[p], percent(loss), *(both(self.at(d, p, loss)[thief]) for d in PQ)] for p in PATTERNS for loss in LOSSES]

    def cost_table(self):
        return ["Chat pattern", "Lost", *(SHORT[d] for d in PQ)], [[PATTERNS[p], percent(loss), *(num(self.at(d, p, loss)["extra"], 0) for d in PQ)] for p in PATTERNS for loss in (0, 0.5)]

    def today_table(self):
        return ["Chat pattern", *(f"{percent(loss)} lost" for loss in LOSSES)], [[PATTERNS[p], *(both(self.at("pieces32", p, loss)["today"]) for loss in LOSSES)] for p in PATTERNS]

    def bytes_table(self):
        return (["Design", "Average bytes added to a message", "Largest addition to one message", "Median of later messages read", "Worst 5%"],
                [[DESIGNS[d], num(self.at(d)["extra"], 0), num(self.at(d)["extra_max"]), *(("all", "all") if d == "classical" else
                                                                                        (n(self.at(d)["later"]["median"]), n(self.at(d)["later"]["worst"])))] for d in DESIGNS])

    def waiting_table(self):
        return (["Chat pattern", *(f"{percent(loss)} lost" for loss in LOSSES)],
                [[PATTERNS[p], *(num(v, 1) if (v := self.at("pieces32", p, loss)["on_the_way"]) else "0" for loss in LOSSES)] for p in PATTERNS])

    @property
    def delay_size(self):
        cell = next(iter(self.s["delay"].values()))
        return f"Each line comes from {cell['conversations']} conversations and {num(cell['thefts'])} thefts."

    def delay_table(self):
        rows = sorted(self.s["delay"].items(), key=lambda kv: float(kv[0]))
        return (["Average delay, in messages", "Median (worst 5%), thief with a quantum computer", "Median (worst 5%), thief without", "Earlier messages still on their way, average"],
                [["none" if float(k) == 0 else num(float(k)), both(c["later"]), both(c["today"]), num(c["on_the_way"], 1)] for k, c in rows])

    def checks(self):
        """(what, how many, result in words, passed or not)"""
        s, c, k = self.s, self.s["checker"], self.s["kem"]
        talk = lambda name: s[name]["different_keys"] + s[name]["stuck"] + s[name]["wrong_text"] + s[name]["refused"] == 0
        out = [("Random conversations with the quick stand-in for ML-KEM: both sides have the same keys, none gets stuck",
                f"{num(s['soak']['conversations'])} conversations, {num(s['soak']['messages'])} messages", f"{num(s['soak']['different_keys'])} with different keys, {num(s['soak']['stuck'])} stuck", talk("soak")),
               ("The same with real ML-KEM-768", f"{num(s['real']['conversations'])} conversations, {num(s['real']['messages'])} messages",
                f"{num(s['real']['different_keys'])} with different keys, {num(s['real']['stuck'])} stuck", talk("real")),
               ("The split ML-KEM-768 agrees with the cryptography package, in both directions and for damaged ciphertexts", f"{num(k['trials'])} fresh keys",
                f"{num(min(k['keys_equal'], k['they_open_ours'], k['we_open_theirs'], k['damaged_equal']))} agree", len(set(k.values())) == 1),
               ("Altered messages are noticed, and the conversation goes on", f"{num(s['soak']['altered'] + s['real']['altered'])} altered messages",
                f"{num(s['soak']['altered_missed'] + s['real']['altered_missed'])} missed", s["soak"]["altered_missed"] + s["real"]["altered_missed"] == 0),
               ("The copied keys open exactly the messages they should, and stop where the new secret takes over", f"{num(c['checked'])} answers of the exposure checker",
                f"{num(c['disagree'])} differ from the prediction", c["disagree"] == 0),
               ("No message that the copied phone had already sent or read can be opened", f"{num(c['thefts'])} thefts", f"{num(c['past_readable'])} opened", c["past_readable"] == 0),
               ("Real ML-KEM-768 and the stand-in give the same counts for the same conversation", f"{num(s['same']['conversations'])} conversations run twice", f"{num(s['same']['equal'])} equal",
                s["same"]["equal"] == s["same"]["conversations"])]
        if "demo" in s:
            d = s["demo"]
            out.append(("Live demo with three containers: the relay's recording holds no plain text", f"{num(d['messages'])} messages, {num(d['bytes_recorded'])} bytes recorded",
                        f"{num(len(d['leaks']))} texts found", d["good"]))
        return out


METHOD = lambda f: [
    "Alice and Bob each run two ratchets, as in Signal's Triple Ratchet. The message ratchet uses X25519 and gives every message its own key. The KEM ratchet makes a new "
    "ML-KEM-768 secret over many messages: the key and the ciphertext are cut into pieces with spare pieces, and any sufficient set of pieces rebuilds them. A message needs one key from each ratchet.",
    "A simulator plays conversations with four chat patterns over a network that loses, delays and reorders messages. At 32 moments in each conversation it copies the whole state of one phone, and then of the other. "
    "The exposure checker gets that copy and the recording of all traffic, makes every key it can, and tries to decrypt every message. "
    "There are two thieves. One has only the copy and the recording. The other also has a quantum computer later, which the simulator plays by handing over the private key behind every X25519 public key in the recording.",
    f"Every entry in the large table comes from {f.group} and {num(f.at('pieces32')['thefts'])} thefts. {f.spread} "
    "Most conversations use a quick stand-in for ML-KEM with the same sizes and the same interface. Real ML-KEM-768 is used in its own runs, listed above, and gives the same counts.",
]
LIMITS = [
    "This is for study only. It is not constant-time, Python can't reliably delete keys from memory, and nobody has reviewed it. Do not use it for real messages.",
    "The handshake that starts a real conversation is left out: every run starts from a secret made for that run. Header encryption and group chats are left out too.",
    "The thief copies the keys once and only listens. A thief who stays on the phone, or who changes messages with the copied keys, is a harder case that was not studied.",
    "The relay sees who writes when, and how much. The numbers count messages, not time, and come from invented chat patterns.",
]


def results_page(f):
    s, at = f.s, f.at
    ninety, half = at("pieces32", "ninety")["later"]["median"] / at("pieces32")["later"]["median"], at("pieces32", loss=0.5)["later"]["median"] / at("pieces32")["later"]["median"]
    p32 = at("pieces32")
    checks = f.checks()
    parts = [
        tiles([(n(p32["later"]["median"]), "later messages readable after a theft, median", f"32-byte pieces, taking turns, no losses. Worst 5%: {n(p32['later']['worst'])} or more."),
               (num(p32["extra"], 0) + " bytes", "added to an average message", f"The largest addition to one message is {num(p32['extra_max'])} bytes."),
               (num(s["checker"]["past_readable"]), "earlier messages opened", f"In {num(f.thefts)} thefts, among messages the phone had already sent or read."),
               (num(s["soak"]["stuck"]), "conversations stuck", f"Out of {num(s['soak']['conversations'])} random ones, with losses, delays and altered messages.")]),
        section("Smaller pieces add fewer bytes and leave more messages readable",
                bars([(SHORT[d], [whole_number(at(d)["later"]["median"]), at(d)["later"]["worst"]]) for d in PQ], ("Median", "Worst 5%: this many or more")),
                f"Sending the whole key once every 50 messages recovers sooner than 32-byte pieces, and adds {num(at('every50')['extra'], 0)} instead of {num(p32['extra'], 0)} bytes to an average message. "
                f"The price is that single messages grow by up to {num(at('every50')['extra_max'])} bytes, "
                f"which a network or a watching stranger can notice. With 32-byte pieces no message grows by more than {num(p32['extra_max'])} bytes.",
                table(*f.bytes_table()),
                note="Later messages that the copied keys open. Taking turns, no losses, thief with a quantum computer."),
        section(f"A one-sided chat takes {num(ninety, 1)} times as long to recover",
                bars([(PATTERNS[p], [whole_number(at(d, p)["later"]["median"]) for d in PQ]) for p in PATTERNS], [SHORT[d] for d in PQ]),
                "Recovery needs messages in both directions. When one side is silent, pieces travel one way only and the exchange has to wait.",
                note="Median of later messages readable, no losses, thief with a quantum computer."),
        section(f"Losing half of all messages makes recovery {num(half, 1)} times as long with 32-byte pieces",
                lines([percent(loss) for loss in LOSSES], {SHORT[d]: [whole_number(at(d, "turns", loss)["later"]["median"]) for loss in LOSSES] for d in PQ}, "Messages lost", "Later messages readable, median"),
                "No single piece matters: spare pieces replace lost ones, so losses slow the exchange down but never stop it.",
                note="Taking turns, thief with a quantum computer."),
        section("All chat patterns, losses and piece sizes", table(*f.big_table()),
                "The next table has the price: the average number of bytes that each design adds to a message. Counters, piece numbers and authentication data are included.", table(*f.cost_table()),
                note="Median of later messages readable, and in brackets the worst 5% (this many or more). Thief with a quantum computer."),
        section("Without a quantum computer the thief is shut out much sooner", table(*f.today_table()),
                "This is the work of X25519, the classical half. A new X25519 key takes over as soon as the other side has answered, so it depends on who writes, hardly on ML-KEM or the piece size.",
                f"Without ML-KEM the picture changes for the thief who can wait: in all {num(f.never)} thefts with X25519 only, every later message was readable to the end of the conversation.",
                note="Median of later messages readable (worst 5%) with 32-byte pieces."),
        section("The copied phone can still open messages that were lost or late, and so can the thief", table(*f.waiting_table()),
                "A phone must be able to open a message that arrives late, so it keeps the keys of messages it has missed. Here it keeps them for up to 1,000 received messages. "
                "Whoever copies the phone gets those keys too. They open messages from before the copy that the phone never received. This is a cost of accepting late messages, and a shorter limit makes it smaller.",
                note="Earlier messages, lost or still on their way, that the copy opened. Average for each theft, 32-byte pieces."),
    ]
    if s["delay"]:
        shortest, *_, longest = sorted(s["delay"], key=float)
        slower = s["delay"][longest]["later"]["median"] / s["delay"][shortest]["later"]["median"]
        parts.append(section(f"With an average delay of {num(float(longest))} messages, recovery takes {num(slower, 1)} times as long", table(*f.delay_table()), note=f"32-byte pieces, a random sender for every message, no losses. {f.delay_size}"))
    parts += [
        section("Every check passed" if all(ok for *_, ok in checks) else "Some checks did not pass",
                grid(["Size of the check", "Result"], [(what, [("info", size), ("good" if ok else "bad", result)]) for what, size, result, ok in checks], "Check"),
                "The checker itself is tested by breaking things on purpose. With recovery turned off it opens every later message. With a new secret that is made but not mixed in, it opens them too, although Alice and Bob notice nothing."),
        section("How it was measured", *METHOD(f)),
        section("Limits", *LIMITS),
    ]
    if "demo" in s:
        d = s["demo"]
        c, q = d["theft"]["copy"], d["theft"]["copy_and_quantum"]
        parts.insert(-3, section("The live demo: a relay that sees only locked messages",
                                 f"Alice, Bob and a mail relay ran in three containers and exchanged {num(d['messages'])} messages with real ML-KEM-768. The relay lost {num(d['fate']['lost'])} and delivered {num(d['fate']['late'])} late. "
                                 f"Both phones read everything that arrived. None of the texts was in the relay's recording, while the same search does find a text that is planted there.",
                                 f"Alice's keys were copied before message {num(d['copied_before_message'])}. The copy alone opened {num(c['readable_later'])} of the {num(c['tried_later'])} later messages. With a quantum computer as well it was {num(q['readable_later'])}."))
    links = [("The story", "story.html"), ("The code", "https://github.com/DarshanC27/pqc-messaging-ratchet"), ("All projects", "https://darshanc27.github.io/post-quantum-lab/")]
    return page(TITLE, f.answer, *parts, project="Post-quantum messaging ratchet", tagline=QUESTION, links=links)


def markdown(head, rows):
    cell = lambda v: num(v) if not isinstance(v, str) else v
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "|".join(["---"] + ["---:"] * (len(head) - 1)) + "|", *("| " + " | ".join(map(cell, r)) + " |" for r in rows)])


def fill(path, blocks):
    """Replaces what stands between <!-- saved: name --> and <!-- end -->."""
    text = path.read_text(encoding="utf-8")
    for name, new in blocks.items():
        text, times = re.subn(rf"(<!-- saved: {name} -->\n).*?(<!-- end -->)", lambda m: m[1] + new + "\n" + m[2], text, flags=re.S)
        assert times, f"{path.name} has no place for {name}"
    path.write_text(text, encoding="utf-8", newline="\n")


def project_json(f):
    s, p32 = f.s, f.at("pieces32")
    path = ROOT / "project.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data |= {"title": TITLE, "question": QUESTION, "answer": f.answer,
             "headline": [{"value": n(p32["later"]["median"]), "label": "later messages readable after a theft (median, 32-byte pieces, taking turns, quantum thief)"},
                          {"value": num(p32["extra"], 0) + " bytes", "label": "added to an average message by the 32-byte pieces"},
                          {"value": num(s["checker"]["past_readable"]), "label": f"already handled messages opened in {num(f.thefts)} simulated thefts"}]}
    if "tests" in s:
        data["tests"] |= s["tests"]
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def main():
    options = argparse.ArgumentParser()
    options.add_argument("--results", default="results")
    options.add_argument("--out", default=".")
    options = options.parse_args()
    s = summarise(ROOT / options.results)
    f, out = Facts(s), ROOT / options.out
    write = lambda path, text: path.write_text(text, encoding="utf-8", newline="\n")
    write(out / "results.html", results_page(f))
    write(out / "story.html", story.make(s))
    if options.out == ".":
        write(ROOT / "results/summary.json", json.dumps(s, indent=1) + "\n")
        write(ROOT / "docs/architecture.svg", architecture.make())
        write(ROOT / "docs/states.md", states.text())
        project_json(f)
        checks = markdown(["Check", "Size", "Result"], [[a, b, c] for a, b, c, _ in f.checks()]).replace("---:", "---")
        tests = "\n".join([f"`python run.py tests`: {', '.join(f'{v} {k}' for k, v in s.get('tests', {}).items())}. The list is in [results/tests.txt](results/tests.txt)."])
        fill(ROOT / "README.md", {"found": "\n".join(f"- {x}" for x in f.found), "tests": tests})
        fill(ROOT / "REPORT.md", {"answer": f.answer, "bytes": markdown(*f.bytes_table()), "later": markdown(*f.big_table()), "spread": f"Each combination has {f.group} and {num(f.at('pieces32')['thefts'])} thefts. {f.spread}", "today": markdown(*f.today_table()), "cost": markdown(*f.cost_table()),
                                  "waiting": markdown(*f.waiting_table()), "delay": f.delay_size + "\n\n" + markdown(*f.delay_table()), "checks": checks, "tests": tests})
    print("Wrote the pages" + (" and the documents" if options.out == "." else "") + f" from {options.results}/")


if __name__ == "__main__":
    main()
