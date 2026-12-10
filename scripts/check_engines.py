"""E1: imprime versão e ok/indisponível de cada motor (e salva em results/raw/env.json)."""
import json
import os
import platform
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from regexfuzz import ENGINES  # noqa: E402
from regexfuzz.harness import Harness  # noqa: E402


def versions():
    v = {}
    v["re"] = "Python " + platform.python_version()
    try:
        import regex
        v["regex"] = regex.__version__
    except ImportError:
        v["regex"] = None
    try:
        from importlib.metadata import version
        import re2  # noqa: F401
        v["re2"] = "google-re2 " + version("google-re2")
    except Exception:
        v["re2"] = None
    try:
        from regexfuzz.engines import Pcre2Engine
        v["pcre2"] = Pcre2Engine().version()
    except Exception:
        v["pcre2"] = None
    try:
        v["node"] = "Node " + subprocess.check_output(["node", "--version"], text=True).strip()
    except Exception:
        v["node"] = None
    return v


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "raw"))
    out = ap.parse_args().out
    v = versions()
    status = {}
    avail = [e for e in ENGINES if v[e]]
    with Harness(avail) as h:
        for e in ENGINES:
            ok = False
            if v[e]:
                r = h.run(e, "a(b)?c", "ac", "fullmatch")
                ok = r["ok"] and r["span"] == (0, 2) and r["groups"] == (None,)
            status[e] = "ok" if ok else "indisponível"
            print(f"{e:6s} {str(v[e]):32s} {status[e]}")
    freeze = subprocess.check_output([sys.executable, "-m", "pip", "freeze"], text=True)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "env.json"), "w") as f:
        json.dump({"versions": v, "status": status, "python": sys.version,
                   "platform": platform.platform(), "pip_freeze": freeze.splitlines()}, f, indent=1)


if __name__ == "__main__":
    main()
