// Worker persistente do V8 (mitigação A7): uma requisição JSON por linha.
// Mesmo protocolo do worker Python (ver engines.py).
const readline = require("readline");
const rl = readline.createInterface({ input: process.stdin });
const out = (o) => process.stdout.write(JSON.stringify(o) + "\n");

function run(rx, s) {
  const m = rx.exec(s);
  if (m === null) return { m: false };
  const groups = [];
  for (let g = 1; g < m.indices.length; g++) {
    const sp = m.indices[g];
    groups.push(sp === undefined ? null : [sp[0], sp[1]]);
  }
  return { m: true, span: [m.indices[0][0], m.indices[0][1]], groups };
}

rl.on("line", (line) => {
  const req = JSON.parse(line);
  let search, full;
  try {
    // flag d: índices dos grupos; fullmatch como ^(?:r)$ (sem flag m, $ só no fim)
    search = new RegExp(req.p, "d");
    full = new RegExp("^(?:" + req.p + ")$", "d");
  } catch (e) {
    out({ c: "err", e: String(e.message).slice(0, 200) });
    return;
  }
  out({ c: "ok" });
  for (const [s, op] of req.items) {
    try {
      out(run(op === "fullmatch" ? full : search, s));
    } catch (e) {
      out({ rterr: String(e.message).slice(0, 200) });
    }
  }
});
