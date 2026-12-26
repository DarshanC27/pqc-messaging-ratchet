"""The mail relay. It keeps messages for whoever is away, loses some, holds some back, and records every byte it is given.

Each request is one line of JSON on its own connection:
  {"op": "put", "from": "alice", "to": "bob", "data": base64}
  {"op": "get", "who": "bob", "wait": seconds}      answers with the packets that are waiting, and whether that was all
  {"op": "done", "who": "alice"}                    no more messages will come from Alice
"""
import argparse
import json
import random
import socketserver
import threading


class Relay(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True

    def __init__(self, address, log, loss, late, seed):
        super().__init__(address, Handler)
        self.log, self.loss, self.late, self.rng = open(log, "w", encoding="utf-8", newline="\n"), loss, late, random.Random(seed)
        self.change = threading.Condition()
        self.ready, self.held, self.finished = {}, {}, set()
        self.count = 0

    def put(self, request):
        with self.change:
            self.count += 1
            fate = "lost" if self.rng.random() < self.loss else "late" if self.rng.random() < self.late else "sent"
            self.log.write(json.dumps({"n": self.count, "from": request["from"], "to": request["to"], "fate": fate,
                                       "data": request["data"]}) + "\n")
            self.log.flush()
            ready, held = self.ready.setdefault(request["to"], []), self.held.setdefault(request["to"], [])
            if fate == "late":
                held.append([self.rng.randint(1, 4), request["data"]])  # let this many later messages go first
            elif fate == "sent":
                ready.append(request["data"])
                for entry in held:
                    entry[0] -= 1
                ready.extend(data for left, data in held if left <= 0)
                held[:] = [entry for entry in held if entry[0] > 0]
            self.change.notify_all()
        return {}

    def get(self, request):
        who = request["who"]
        with self.change:
            self.change.wait_for(lambda: self.ready.get(who) or self._over(who), timeout=request["wait"])
            packets = self.ready.pop(who, [])
            if self._over(who):
                packets += [data for _, data in self.held.pop(who, [])]
            return {"packets": packets, "over": self._over(who)}

    def done(self, request):
        with self.change:
            self.finished.add(request["who"])
            self.change.notify_all()
        return {}

    def _over(self, who):
        return bool(self.finished - {who})


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        request = json.loads(self.rfile.readline())
        answer = {"put": self.server.put, "get": self.server.get, "done": self.server.done}[request["op"]](request)
        self.wfile.write(json.dumps(answer).encode() + b"\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--listen", default="0.0.0.0:7100")
    parser.add_argument("--log", required=True)
    parser.add_argument("--loss", type=float, default=0.05)
    parser.add_argument("--late", type=float, default=0.05)
    parser.add_argument("--seed", default="relay")
    options = parser.parse_args()
    host, port = options.listen.split(":")
    with Relay((host, int(port)), options.log, options.loss, options.late, options.seed) as relay:
        print("relay ready", flush=True)
        relay.serve_forever()


if __name__ == "__main__":
    main()
