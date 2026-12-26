"""The saved long runs: were they as large as the report says, and did every check in them pass?"""
import json
import random
import unittest
from pathlib import Path

from sim.campaign import DELAYS, DESIGNS, GRID_PATTERNS, LOSSES, soak_job, theft_job

RESULTS = Path(__file__).resolve().parent.parent / "results"


def saved(name):
    path = RESULTS / f"{name}.jsonl"
    if not path.exists():
        raise unittest.SkipTest(f"no saved run {path.name}")
    return [json.loads(row) for row in path.read_text().splitlines()]


class SavedRuns(unittest.TestCase):
    def test_10000_agreements_of_the_split_mlkem(self):
        rows = saved("kem")
        trials = sum(r["trials"] for r in rows)
        self.assertGreaterEqual(trials, 10_000)
        for check in ("keys_equal", "they_open_ours", "we_open_theirs", "damaged_equal"):
            self.assertEqual(sum(r[check] for r in rows), trials, check)

    def test_100000_random_conversations(self):
        rows = saved("soak")
        self.assertGreaterEqual(sum(r["conversations"] for r in rows), 100_000)
        self.assertEqual(len({json.dumps(r["job"]) for r in rows}), len(rows))
        for wrong in ("wrong_text", "refused", "different_keys", "stuck", "altered_missed"):
            self.assertEqual(sum(r[wrong] for r in rows), 0, wrong)
        self.assertGreater(sum(r["altered"] for r in rows), 10_000)

    def test_random_conversations_with_real_mlkem(self):
        rows = saved("real")
        self.assertGreaterEqual(sum(r["conversations"] for r in rows), 1000)
        for wrong in ("wrong_text", "refused", "different_keys", "stuck", "altered_missed"):
            self.assertEqual(sum(r[wrong] for r in rows), 0, wrong)

    def test_the_thefts(self):
        rows = saved("grid") + saved("delay") + saved("same")
        cells = {tuple(r["job"][:3]) for r in rows if r["job"][1] in GRID_PATTERNS}
        self.assertEqual(cells, {(d, p, loss) for d in DESIGNS for p in GRID_PATTERNS for loss in LOSSES})
        self.assertEqual({r["job"][3] for r in saved("delay")}, set(DELAYS))
        for wrong in ("disagree", "past_readable", "wrong_text", "refused"):
            self.assertEqual(sum(r[wrong] for r in rows), 0, wrong)
        for r in rows:
            for theft in r["thefts"]:
                self.assertEqual(bool(theft[7]), r["job"][0] == "classical")  # only X25519 alone never recovers

    def test_real_mlkem_and_the_stand_in_give_the_same_results(self):
        grid = {tuple(r["job"][:5]): r for r in saved("grid")}
        for r in saved("same"):
            for field in ("messages", "epochs", "extra_bytes", "extra_max", "thefts"):
                self.assertEqual(r[field], grid[tuple(r["job"][:5])][field], (r["job"], field))

    def test_a_saved_conversation_can_be_repeated(self):
        for name, work in (("soak", soak_job), ("grid", theft_job)):
            rows = saved(name)
            row = min(random.Random(name).sample(rows, min(40, len(rows))), key=lambda r: r["cpu_seconds"])
            again = work(tuple(row["job"]))
            self.assertEqual(json.loads(json.dumps(again)), {k: v for k, v in row.items() if k not in ("job", "cpu_seconds")})

    def test_the_saved_demo(self):
        path = RESULTS / "demo.json"
        if not path.exists():
            self.skipTest("no saved demo")
        demo = json.loads(path.read_text())
        self.assertTrue(demo["good"])
        self.assertTrue(demo["recovered"])  # both thieves were shut out before the end


if __name__ == "__main__":
    unittest.main()
