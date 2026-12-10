"""M2: roda a campanha descrita em configs/campaign.json em lotes justos.

Cada lote roda ao mesmo tempo `per_config` repetições de CADA configuração
(3 processos se per_config = 1; 6 se per_config = 2). Assim as três
configurações sofrem a mesma contenção de CPU. O próximo lote só começa
quando o anterior termina. Um monitor grava RAM disponível e carga a cada 15 s.

Uso:  python scripts/run_campaign.py                         # campanha completa
      python scripts/run_campaign.py --resume                # pula runs já terminados
      python scripts/run_campaign.py --pilot 120 --per-config 2 --out results/pilot_fase2/p6
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def meminfo():
    d = {}
    for line in open("/proc/meminfo"):
        k, v = line.split(":")
        d[k] = int(v.split()[0])
    return d


def cpu_times():
    f = open("/proc/stat").readline().split()[1:]
    v = list(map(int, f))
    idle = v[3] + v[4]
    return sum(v), idle


def monitor(path, stop, t0):
    """Grava (tempo, MB disponíveis, carga 1 min, % CPU ocupada) a cada 15 s."""
    with open(path, "w") as f:
        f.write("t_s,mem_available_mb,swap_used_mb,load1,cpu_busy_pct\n")
        tot0, idle0 = cpu_times()
        while not stop.wait(15):
            m = meminfo()
            tot, idle = cpu_times()
            busy = 100 * (1 - (idle - idle0) / max(1, tot - tot0))
            tot0, idle0 = tot, idle
            load = float(open("/proc/loadavg").read().split()[0])
            f.write(f"{time.monotonic() - t0:.0f},{m['MemAvailable'] // 1024},"
                    f"{(m['SwapTotal'] - m['SwapFree']) // 1024},{load},{busy:.1f}\n")
            f.flush()
            if m["MemAvailable"] < 600 * 1024:
                print(f"AVISO: só {m['MemAvailable'] // 1024} MB de RAM disponíveis", flush=True)


def batches(runs, per_config):
    reps = sorted({r["rep"] for r in runs})
    out = []
    for k in range(0, len(reps), per_config):
        chunk = set(reps[k:k + per_config])
        out.append([r for r in runs if r["rep"] in chunk])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", type=float, default=None, help="piloto: duração em s, só o 1º lote")
    ap.add_argument("--per-config", type=int, default=None, help="repetições de cada config por lote")
    ap.add_argument("--out", default=None, help="pasta de saída (padrão results/raw)")
    ap.add_argument("--resume", action="store_true", help="não repete runs com .json já gravado")
    ap.add_argument("--config-file", default=os.path.join(ROOT, "configs", "campaign.json"))
    a = ap.parse_args()
    cfg = json.load(open(a.config_file))
    runs, dur = cfg["runs"], cfg["duration_s"]
    per = a.per_config or cfg["per_config_per_batch"]
    out = a.out or os.path.join(ROOT, "results", "raw")
    out = out if os.path.isabs(out) else os.path.join(ROOT, out)
    plan = batches(runs, per)
    if a.pilot:
        plan, dur = plan[:1], a.pilot
    os.makedirs(out, exist_ok=True)
    shutil.copy(a.config_file, os.path.join(out, "campaign_config.json"))
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "check_engines.py"), "--out", out],
                   check=True)
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    t0 = time.monotonic()
    stop = threading.Event()
    mon = threading.Thread(target=monitor, args=(os.path.join(out, "monitor.csv"), stop, t0), daemon=True)
    mon.start()
    try:
        for b, batch in enumerate(plan, 1):
            procs = []
            for r in batch:
                prefix = os.path.join(out, f"{r['config']}_r{r['rep']}")
                if a.resume and os.path.exists(prefix + ".json"):
                    continue
                cmd = [sys.executable, "-m", "regexfuzz.campaign", "--config", r["config"],
                       "--seed", str(r["seed"]), "--duration", str(dur), "--out", prefix,
                       "--batch", str(b)]
                procs.append((r, subprocess.Popen(cmd, env=env)))
                print(f"[{time.monotonic() - t0:6.0f}s] lote {b}: iniciou {r['config']}_r{r['rep']} "
                      f"seed={r['seed']}", flush=True)
            for r, p in procs:
                p.wait()
                print(f"[{time.monotonic() - t0:6.0f}s] lote {b}: terminou {r['config']}_r{r['rep']} "
                      f"rc={p.returncode}", flush=True)
    finally:
        stop.set()
        mon.join()


if __name__ == "__main__":
    main()
