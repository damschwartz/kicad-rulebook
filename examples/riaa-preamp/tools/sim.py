"""Simulate design.py with ngspice: DC operating point, RIAA response and distortion.

  python tools/sim.py          (needs ngspice on PATH)
"""
import math
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import design  # noqa: E402


def riaa_db(f):
    w = 2j * math.pi * f
    return 20 * math.log10(abs((1 + w * 318e-6) / ((1 + w * 3180e-6) * (1 + w * 75e-6))))


def run(control):
    net = design.spice() + f".include {os.path.join(HERE, 'models.lib')}\n.control\nset noaskquit\n{control}\n.endc\n.end\n"
    with tempfile.TemporaryDirectory() as d:
        cir = os.path.join(d, "riaa.cir")
        open(cir, "w").write(net.replace("@DIR@", d))
        out = subprocess.run(["ngspice", "-b", cir], capture_output=True, text=True).stdout
        data = os.path.join(d, "ac.txt")
        rows = [list(map(float, x.split())) for x in open(data) if x.strip()] if os.path.exists(data) else []
    return out, rows


def main():
    out, _ = run("op\nprint v(out1) v(out2) v(e1) v(e2) i(vp) i(vm)")
    dc = {k: float(v) for k, v in re.findall(r"^(\S+) = (\S+)$", out, re.M)}
    print("DC: stage outputs {:+.2f} V / {:+.2f} V, supply {:.1f} mA / {:.1f} mA per rail".format(
        dc["v(out1)"], dc["v(out2)"], abs(1e3 * dc["i(vp)"]), abs(1e3 * dc["i(vm)"])))

    _, rows = run("ac dec 50 10 100k\nlet g = db(v(out))\nwrdata @DIR@/ac.txt g")
    f = [r[0] for r in rows]
    g = [r[1] for r in rows]
    k = min(range(len(f)), key=lambda i: abs(f[i] - 1000))
    off = g[k] - riaa_db(f[k])
    err = [(fr, gg - riaa_db(fr) - off) for fr, gg in zip(f, g) if 20 <= fr <= 20000]
    hi, lo = max(e for _, e in err), min(e for _, e in err)
    print(f"gain at 1 kHz: {g[k]:.1f} dB;  RIAA error 20 Hz-20 kHz: {hi:+.2f} / {lo:+.2f} dB")

    out, _ = run("tran 2u 30m 10m\nfourier 1k v(out)")
    thd = re.search(r"THD:\s*([\d.eE+-]+)", out)
    print(f"THD at 5 mV / 1 kHz in: {float(thd.group(1)):.4f} %" if thd else "THD: not found")
    ok = abs(hi) < 0.2 and abs(lo) < 0.2 and 40 < g[k] < 46
    print("OK" if ok else "out of limits")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
