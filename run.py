"""One command for the whole project (Windows, macOS or Linux; needs Python 3 and Docker).

  python run.py          everything: tests, all long runs, the live demo and the pages (about 50 minutes the first time)
  python run.py quick    the same at a small scale, kept apart in results/work/quick (a few minutes)
  python run.py tests    only the tests, including a short live demo
  python run.py demo     only the live demo: Alice, Bob and a mail relay in three containers
  python run.py report   only rebuild the pages from the saved results

Long runs save every finished part at once, so a run that was stopped carries on where it was. Everything runs in Docker
containers with a memory limit. Only making the image, the first time, uses the internet. No port is opened on this computer.
"""
import functools
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IMAGE = "pqclab-p06-tools:1"
NETWORK, SUBNET = "pqclab-p06-chat", "10.77.6.0/24"
RELAY, ALICE, BOB = "10.77.6.10", "10.77.6.11", "10.77.6.12"
RUNS = ("kem", "soak", "real", "grid", "delay", "same")


def docker(*args, **options):
    return subprocess.run(["docker", *map(str, args)], check=options.pop("check", True), **options)


@functools.cache
def processors():
    """How many processors Docker has. It refuses a limit above that."""
    answer = subprocess.run(["docker", "info", "--format", "{{.NCPU}}"], capture_output=True, text=True).stdout.strip()
    return min(4, int(answer)) if answer.isdigit() and answer != "0" else 1


def make_image():
    if subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0:
        return
    print("Making the image (first time only)...", flush=True)
    extra = os.environ.get("EXTRA_CA_CERT")  # only for networks that inspect web traffic
    docker("build", *(["--secret", f"id=extra_ca,src={extra}"] if extra else []), "-t", IMAGE, ROOT / "docker",
           env={**os.environ, "DOCKER_BUILDKIT": "1"})


def limits(name, memory, cpus=1):
    """The same careful settings for every container."""
    as_me = ["--user", f"{os.getuid()}:{os.getgid()}"] if hasattr(os, "getuid") else []
    return ["--name", f"pqclab-p06-{name}", "--memory", memory, "--cpus", str(min(cpus, processors())), "--cap-drop", "ALL", "--security-opt",
            "no-new-privileges", "-e", "HOME=/tmp", *as_me]


def box(name, *command, memory="900m", cpus=4, check=True):
    """Runs one command in a container without any network. The project folder is mounted at /work."""
    began, command = time.time(), [str(part) for part in command]
    done = docker("run", "--rm", *limits(f"{name}-{os.getpid()}", memory, cpus), "--network", "none", "-v", f"{ROOT}:/work", IMAGE,
                  "nice", "-n", "10", "python", *command, check=check)
    print(f"-- {' '.join(command)}: {time.time() - began:.0f} s\n", flush=True)
    return done.returncode


def live_demo(folder, messages, copy_at, save=None):
    """Alice, Bob and a relay on a network of their own that has no way out. Afterwards the recording is checked."""
    folder = ROOT / folder
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    names = [f"pqclab-p06-{n}" for n in ("relay", "alice", "bob")]

    def tidy():
        docker("rm", "-f", *names, check=False, capture_output=True)
        docker("network", "rm", NETWORK, check=False, capture_output=True)

    def start(name, address, *command):
        docker("run", "-d", *limits(name, "120m"), "--network", NETWORK, "--ip", address, "-e", "START_SECRET",
               "-v", f"{ROOT}:/work:ro", "-v", f"{folder}:/out", IMAGE, "python", "-m", *command,
               stdout=subprocess.DEVNULL, env={**os.environ, "START_SECRET": secret if name != "relay" else ""})

    secret = secrets.token_hex(96)  # made for this run, given to both phones, saved nowhere
    began = time.time()
    tidy()
    try:
        docker("network", "create", "--internal", "--subnet", SUBNET, NETWORK, stdout=subprocess.DEVNULL)
        start("relay", RELAY, "demo.relay", "--log", "/out/traffic.jsonl")
        start("bob", BOB, "demo.phone", "bob", "--messages", messages)
        start("alice", ALICE, "demo.phone", "alice", "--messages", messages, "--copy-at", copy_at)
        for name in names[1:]:
            docker("wait", name, stdout=subprocess.DEVNULL, timeout=600)
            docker("logs", name)
    finally:
        tidy()
    print(f"-- live demo: {time.time() - began:.0f} s\n", flush=True)
    where = folder.relative_to(ROOT).as_posix()
    return box("check", "-m", "demo.check", where, *(["--save", save] if save else []), memory="300m", cpus=1, check=False)


def tests():
    demo = live_demo("results/work/demo-test", 60, 20, "results/work/demo-test/result.json")
    if demo:
        print("The live demo did not pass its checks. The tests below say more.", flush=True)
    return box("tests", "tests/run_all.py", check=False)


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what not in ("all", "quick", "tests", "demo", "report"):
        sys.exit(__doc__)
    make_image()
    failed = 0
    if what == "tests":
        failed = tests()
    elif what == "demo":
        failed = live_demo("results/work/demo", 130, 40, "results/demo.json")
    elif what == "report":
        box("report", "tools/report.py", memory="300m", cpus=1)
    elif what == "quick":
        out = "results/work/quick"
        shutil.rmtree(ROOT / out, ignore_errors=True)
        failed = tests()
        for name in RUNS:
            box(name, "-m", "sim.campaign", name, "--quick", "--out", out, "--workers", processors())
        failed |= live_demo("results/work/demo", 60, 20, f"{out}/demo.json")
        box("report", "tools/report.py", "--results", out, "--out", out, memory="300m", cpus=1)
        print(f"The small run is in {out}. Open {out}/results.html.")
    else:
        for name in RUNS:
            box(name, "-m", "sim.campaign", name, "--workers", processors())
        failed = live_demo("results/work/demo", 130, 40, "results/demo.json")
        box("report", "tools/report.py", memory="300m", cpus=1)  # the tests compare the documents with the saved runs
        failed |= tests()
        box("report", "tools/report.py", memory="300m", cpus=1)  # and the documents say how many tests passed
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
