"""Stage 7: the relay, the phones and the check on what the relay recorded."""
import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from demo import check

ROOT = Path(__file__).resolve().parent.parent
LIVE = ROOT / "results/work/demo-test"


class LiveDemo(unittest.TestCase):
    def test_the_search_finds_a_planted_text(self):
        text = "Shall we meet at the station?"
        for hidden in (text.encode(), text.upper().encode(), base64.b64encode(text.encode()), base64.b64encode(b"a" + text.encode()),
                       base64.b64encode(b"ab" + text.encode()), b"\0\1station\2"):
            self.assertTrue(check.find_text(os.urandom(500) + hidden + os.urandom(500), [text]), hidden)
        self.assertEqual(check.find_text(os.urandom(5000), [text]), [])

    def test_two_phones_and_a_relay_on_this_machine(self):
        """The same programs as in the live demo, without Docker networks: three processes on the loopback address."""
        with tempfile.TemporaryDirectory() as folder:
            env = {**os.environ, "PYTHONPATH": str(ROOT), "START_SECRET": os.urandom(96).hex()}
            run = lambda *args: subprocess.Popen([sys.executable, "-m", *args], env=env, cwd=ROOT, stdout=subprocess.DEVNULL)
            relay = run("demo.relay", "--listen", "127.0.0.1:7100", "--log", f"{folder}/traffic.jsonl", "--loss", "0.1", "--late", "0.1")
            try:
                common = ("--relay", "127.0.0.1:7100", "--messages", "40", "--piece", "128", "--out", folder)
                phones = [run("demo.phone", "alice", "--copy-at", "12", *common), run("demo.phone", "bob", *common)]
                self.assertEqual([p.wait(timeout=100) for p in phones], [0, 0])
            finally:
                relay.kill()
                relay.wait()
            result = check.check(folder)
            self.assertTrue(result["all_read"])
            self.assertEqual(result["leaks"], [])
            self.assertTrue(result["control_found"])
            self.assertGreaterEqual(result["epochs"], 1)
            for theft in result["theft"].values():
                self.assertEqual((theft["old"], theft["right_text"]), (0, True))
            log = (Path(folder) / "traffic.jsonl").read_text()
            self.assertGreater(result["messages"], 70)
            self.assertNotIn("umbrella", log)

    @unittest.skipUnless((LIVE / "traffic.jsonl").exists(), "the containers of the live demo were not started by run.py")
    def test_the_three_containers(self):
        result = json.loads((LIVE / "result.json").read_text())
        self.assertTrue(result["good"], result)
        self.assertEqual(result, {**check.check(LIVE), "good": True, "recovered": result["recovered"]})


if __name__ == "__main__":
    unittest.main()
