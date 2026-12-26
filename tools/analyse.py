"""Turns the saved runs into the few numbers that the report and the pages show, and saves them in summary.json."""
import collections
import json
import math
from pathlib import Path

DESIGNS = {"classical": "X25519 only", "every50": "Whole key every 50 messages", "pieces32": "32-byte pieces",
           "pieces64": "64-byte pieces", "pieces128": "128-byte pieces", "whole": "Whole key every message"}
PATTERNS = {"turns": "Taking turns", "ninety": "One side sends 90%", "bursts": "Bursts", "day_off": "One phone off for a day"}
LOSSES = (0, 0.05, 0.2, 0.5)


def rows(folder, name):
    path = Path(folder) / f"{name}.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def middle(values):
    values = sorted(values)
    half = len(values) // 2
    return values[half] if len(values) % 2 else (values[half - 1] + values[half]) / 2


def worst(values, share=0.95):
    """The value that 95% of all cases stay at or below."""
    return sorted(values)[math.ceil(share * len(values)) - 1]


def cell(group):
    """Everything about one combination of design, pattern and loss."""
    thefts = [t for r in group for t in r["thefts"]]
    messages = sum(r["messages"] for r in group)
    out = dict(conversations=len(group), thefts=len(thefts), messages=messages,
               extra=round(sum(r["extra_bytes"] for r in group) / messages, 1), extra_max=max(r["extra_max"] for r in group),
               on_the_way=round(sum(t[8] for t in thefts) / len(thefts), 1))
    for name, at in (("today", 2), ("later", 5)):
        counts = [t[at] for t in thefts]
        never = sum(t[at + 2] for t in thefts)
        out[name] = dict(median=middle(counts), worst=worst(counts), most=max(counts), last_median=middle([t[at + 1] for t in thefts]),
                         last_worst=worst([t[at + 1] for t in thefts]), never=never)
        each = [middle([t[at] for t in r["thefts"]]) for r in group]
        out[name]["lowest_conversation"], out[name]["highest_conversation"] = min(each), max(each)
    return out


def summarise(folder):
    grid, delay, same = (collections.defaultdict(list) for _ in range(3))
    for r in rows(folder, "grid"):
        grid[f"{r['job'][0]}/{r['job'][1]}/{r['job'][2]}"].append(r)
    for r in rows(folder, "delay"):
        delay[str(r["job"][3])].append(r)
    out = {"grid": {k: cell(v) for k, v in grid.items()}, "delay": {k: cell(v) for k, v in delay.items()}}
    everything = [r for name in ("grid", "delay") for r in rows(folder, name)]
    if everything:
        out["checker"] = dict(conversations=len(everything), messages=sum(r["messages"] for r in everything),
                              thefts=sum(len(r["thefts"]) for r in everything), checked=sum(r["checked"] for r in everything),
                              **{k: sum(r[k] for r in everything) for k in ("disagree", "past_readable", "wrong_text", "refused")})
    for name in ("soak", "real"):
        runs = rows(folder, name)
        if runs:
            out[name] = {k: sum(r[k] for r in runs) for k in ("conversations", "messages", "read", "epochs", "wrong_text", "refused",
                                                              "different_keys", "stuck", "altered", "altered_missed")}
            out[name]["slowest_finish"] = max(r["slowest_finish"] for r in runs)
    kem = rows(folder, "kem")
    if kem:
        out["kem"] = {k: sum(r[k] for r in kem) for k in ("trials", "keys_equal", "they_open_ours", "we_open_theirs", "damaged_equal")}
    twin = {json.dumps(r["job"][:5]): r for r in rows(folder, "grid")}
    pairs = [(r, twin.get(json.dumps(r["job"][:5]))) for r in rows(folder, "same")]
    fields = ("messages", "epochs", "extra_bytes", "extra_max", "thefts")
    out["same"] = dict(conversations=len(pairs), equal=sum(bool(b) and all(a[f] == b[f] for f in fields) for a, b in pairs))
    out["cpu_minutes"] = round(sum(r["cpu_seconds"] for n in ("kem", "soak", "real", "grid", "delay", "same") for r in rows(folder, n)) / 60)
    demo = Path(folder) / "demo.json"
    if demo.exists():
        out["demo"] = json.loads(demo.read_text())
    tests = Path(folder) / "tests.txt"
    if tests.exists():
        words = tests.read_text().splitlines()[0].replace(",", "").split()
        out["tests"] = {words[i + 1]: int(words[i]) for i in range(0, len(words), 2)}
    return out


if __name__ == "__main__":
    import sys
    s = summarise(sys.argv[1] if len(sys.argv) > 1 else "results")
    print({k: v for k, v in s.items() if k not in ("grid", "delay")})
    for loss in LOSSES:
        for p in PATTERNS:
            print(p, loss, {d: (c["today"]["median"], c["later"]["median"], c["later"]["worst"], c["extra"], c["extra_max"], c["later"]["never"], c["on_the_way"])
                            for d in DESIGNS if (c := s["grid"].get(f"{d}/{p}/{loss}"))})
    for k, c in s["delay"].items():
        print("delay", k, c["today"], c["later"], c["on_the_way"])
