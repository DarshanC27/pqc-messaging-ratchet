"""Runs every test and saves the list in results/tests.txt. Ends with 0 only if nothing failed."""
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class Listed(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.lines, self.count = [], {"passed": 0, "failed": 0, "skipped": 0}

    def startTest(self, test):
        super().startTest(test)
        self.began = time.time()

    def note(self, outcome, test, more=""):
        self.count[outcome] += 1
        module, _, name = test.id().split(".", 1)[1].rpartition(".")[0].partition(".")[0], "", test.id().rpartition(".")[2]
        line = f"{outcome:7s} {time.time() - self.began:6.1f} s  {module}: {name.removeprefix('test_').replace('_', ' ')}{more}"
        self.lines.append(line)
        print(line, flush=True)

    def addSuccess(self, test):
        self.note("passed", test)

    def addSkip(self, test, reason):
        self.note("skipped", test, f" ({reason})")

    def addFailure(self, test, error):
        self.note("failed", test, "\n" + self._exc_info_to_string(error, test))

    addError = addFailure

    def addSubTest(self, test, subtest, error):
        if error:
            self.addFailure(test, error)


def main():
    began, result = time.time(), Listed()
    unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT)).run(result)
    first = ", ".join(f"{n} {outcome}" for outcome, n in result.count.items())
    out = ROOT / "results/tests.txt"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join([first, "", *result.lines, ""]), encoding="utf-8", newline="\n")
    print(f"\n{first} in {time.time() - began:.0f} s")
    sys.exit(1 if result.count["failed"] or not result.count["passed"] else 0)


if __name__ == "__main__":
    main()
