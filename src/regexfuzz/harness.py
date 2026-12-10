"""Harness: API comum sobre workers persistentes, com timeout por chamada.

Cada motor roda num processo separado (mitigação A6). Se uma chamada passa
do timeout, o worker é morto e recriado, o item vira `timeout` e os itens
restantes são reenviados. Saída normalizada por item:
    {"m": bool, "span": [i, j] | None, "groups": [[i, j] | None, ...]}
    {"timeout": True} | {"rterr": ...}
Por padrão: {"compile": "ok" | "err" | "unsupported", "items": [...]}.
"""
import json
import os
import selectors
import subprocess
import sys
import time

from . import ENGINES
from .engines import features, translate

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
TIMEOUT = 1.0


class Worker:
    def __init__(self, engine):
        self.engine = engine
        if engine == "node":
            self.cmd = ["node", os.path.join(HERE, "node_worker.js")]
        else:
            self.cmd = [sys.executable, "-m", "regexfuzz.engines", engine]
        self.restarts = 0
        self.start()

    def start(self):
        env = dict(os.environ, PYTHONPATH=SRC)
        self.proc = subprocess.Popen(self.cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     env=env, bufsize=0)
        self.fd = self.proc.stdout.fileno()
        self.buf = b""

    def restart(self):
        self.proc.kill()
        self.proc.wait()
        self.restarts += 1
        self.start()

    def send(self, pattern, items):
        msg = json.dumps({"p": pattern, "items": items}) + "\n"
        self.proc.stdin.write(msg.encode())

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.kill()
            self.proc.wait()
        except Exception:
            pass


class Harness:
    def __init__(self, engines=ENGINES, timeout=TIMEOUT):
        self.engines = list(engines)
        self.timeout = timeout
        self.workers = {e: Worker(e) for e in self.engines}
        self.sel = selectors.DefaultSelector()
        for w in self.workers.values():
            self.sel.register(w.fd, selectors.EVENT_READ, w)
        self.timeouts = 0

    def close(self):
        for w in self.workers.values():
            w.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def _reregister(self, w, oldfd):
        self.sel.unregister(oldfd)
        self.sel.register(w.fd, selectors.EVENT_READ, w)

    def run_many(self, pattern, items):
        """Roda `items` = [(string, op), ...] em todos os motores.

        Devolve {motor: {"compile": ..., "items": [...]}}.
        """
        feats = features(pattern)
        items = [list(x) for x in items]
        res, state = {}, {}
        for e in self.engines:
            tp = translate(pattern, e, feats)
            if tp is None:
                res[e] = {"compile": "unsupported", "items": []}
                continue
            res[e] = {"compile": None, "items": []}
            state[e] = {"pat": tp, "deadline": time.monotonic() + self.timeout}
            self.workers[e].send(tp, items)
        pending = set(state)
        while pending:
            now = time.monotonic()
            wait = min(state[e]["deadline"] for e in pending) - now
            if wait > 0:
                for key, _ in self.sel.select(wait):
                    w = key.data
                    if w.engine not in pending:
                        continue
                    chunk = os.read(w.fd, 1 << 16)
                    if not chunk:  # worker morreu: trata como timeout
                        state[w.engine]["deadline"] = 0
                        continue
                    w.buf += chunk
                    while b"\n" in w.buf and w.engine in pending:
                        line, w.buf = w.buf.split(b"\n", 1)
                        self._consume(w.engine, json.loads(line), res, state, items, pending)
            now = time.monotonic()
            for e in list(pending):
                if state[e]["deadline"] <= now:
                    self._timeout(e, res, state, items, pending)
        return res

    def _consume(self, e, msg, res, state, items, pending):
        r = res[e]
        state[e]["deadline"] = time.monotonic() + self.timeout
        if "c" in msg:
            if r["compile"] is None:
                r["compile"] = "ok" if msg["c"] == "ok" else "err"
                r["error"] = msg.get("e")
                if "t" in msg:
                    r["etype"], r["internal"] = msg["t"], msg.get("x", False)
                if r["compile"] == "err":
                    pending.discard(e)
            elif msg["c"] != "ok":  # recompilação após restart falhou (não esperado)
                pending.discard(e)
        else:
            r["items"].append(msg)
        if r["compile"] == "ok" and len(r["items"]) == len(items):
            pending.discard(e)
        if not items and r["compile"] == "ok":
            pending.discard(e)

    def _timeout(self, e, res, state, items, pending):
        w, r = self.workers[e], res[e]
        oldfd = w.fd
        w.restart()
        self._reregister(w, oldfd)
        self.timeouts += 1
        if r["compile"] is None:  # travou compilando
            r["compile"] = "err"
            r["error"] = "timeout"
            pending.discard(e)
            return
        r["items"].append({"timeout": True})
        rest = items[len(r["items"]):]
        if not rest:
            pending.discard(e)
            return
        state[e]["deadline"] = time.monotonic() + self.timeout
        w.send(state[e]["pat"], rest)
        # a recompilação manda de novo a linha {"c": "ok"}, que _consume ignora

    def run(self, engine, pattern, string, op):
        """API do plano: run(engine, pattern, string, op) -> {ok, span, groups, error}."""
        r = self.run_many(pattern, [(string, op)])[engine]
        if r["compile"] != "ok":
            return {"ok": False, "span": None, "groups": None,
                    "error": r["compile"] if r["compile"] == "unsupported" else r.get("error")}
        return normalize(r["items"][0])


def normalize(item):
    if "timeout" in item:
        return {"ok": False, "span": None, "groups": None, "error": "timeout"}
    if "rterr" in item:
        return {"ok": False, "span": None, "groups": None, "error": str(item["rterr"])}
    if not item["m"]:
        return {"ok": True, "span": None, "groups": None, "error": None}
    return {"ok": True, "span": tuple(item["span"]),
            "groups": tuple(tuple(g) if g else None for g in item["groups"]), "error": None}
