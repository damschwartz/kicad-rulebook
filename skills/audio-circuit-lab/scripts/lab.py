#!/usr/bin/env python3
"""audio-circuit-lab: design an audio stage from a catalogue of checked topologies and measure it in ngspice.

    python lab.py list
    python lab.py phono  --gain 40 --amp redrobin          # MM phono, RIAA
    python lab.py micpre --gain 50 --ratio 2 --compare     # transformer mic pre, every amp side by side

Each run writes to --out (default ./lab-out/<topology>-<amp>): circuit.cir (runs as is in ngspice), results.json,
report.md and response.png (if matplotlib is installed). Needs Python 3.8+ and ngspice on the PATH.
MIT licence, (c) Damian Schwartz.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = HERE.parent / "models"
KT = 1.380649e-23 * 300

AMPS = {
    "redrobin": ("REDROBIN", ["transistors.lib", "redrobin.lib"],
                 "Red Robin (2520), discrete op-amp, transistor-level model"),
    "opa1612": ("OPA1612_BEH", ["opamps.lib"], "OPA1612-like, behavioural model from datasheet typicals"),
    "ne5532": ("NE5532_BEH", ["opamps.lib"], "NE5532-like, behavioural model from datasheet typicals"),
}
TRANSISTOR_LEVEL = {"redrobin"}

E96 = [100, 102, 105, 107, 110, 113, 115, 118, 121, 124, 127, 130, 133, 137, 140, 143, 147, 150, 154, 158, 162, 165,
       169, 174, 178, 182, 187, 191, 196, 200, 205, 210, 215, 221, 226, 232, 237, 243, 249, 255, 261, 267, 274, 280,
       287, 294, 301, 309, 316, 324, 332, 340, 348, 357, 365, 374, 383, 392, 402, 412, 422, 432, 442, 453, 464, 475,
       487, 499, 511, 523, 536, 549, 562, 576, 590, 604, 619, 634, 649, 665, 681, 698, 715, 732, 750, 768, 787, 806,
       825, 845, 866, 887, 909, 931, 953, 976]
E12 = [10, 12, 15, 18, 22, 27, 33, 39, 47, 56, 68, 82]
E3 = [10, 22, 47]


def snap(x: float, series) -> float:
    d = 10 ** math.floor(math.log10(x))
    cands = [v / series[0] * d * k for v in series for k in (0.1, 1, 10)]
    return min(cands, key=lambda c: abs(math.log(c / x)))


def snap_up(x: float, series) -> float:
    d = 10 ** math.floor(math.log10(x))
    cands = sorted(v / series[0] * d * k for v in series for k in (1, 10))
    return next(c for c in cands if c >= x * 0.999)


def eng(x: float, unit: str = "") -> str:
    for exp, p in ((1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p")):
        if abs(x) >= exp * 0.9999:
            v = x / exp
            s = f"{v:.3g}" if v < 100 else f"{v:.0f}"
            return f"{s}{p}{unit}"
    return f"{x:.3g}{unit}"


def spice(x: float) -> str:
    return f"{x:.6g}"


def db(x: float) -> float:
    return 20 * math.log10(max(abs(x), 1e-30))


def dbu(v_rms: float) -> float:
    return db(v_rms / 0.7746)


# --------------------------------------------------------------------------------------------- topologies

class Design:
    """Parts, netlist builder and what to measure for one topology."""

    def __init__(self):
        self.parts = []  # (ref, value, unit, role, note)

    def part(self, ref, value, unit, role, note=""):
        self.parts.append((ref, value, unit, role, note))
        return value


def riaa_db(f: float) -> float:
    w = 2 * math.pi * f
    t1, t2, t3 = 3180e-6, 318e-6, 75e-6
    h = complex(1, w * t2) / (complex(1, w * t1) * complex(1, w * t3))
    return db(abs(h))


class Phono(Design):
    name = "phono"
    title = "Moving-magnet phono preamp, RIAA (two stages, passive 75 µs)"
    when = ("MM cartridges (2-10 mV at 1 kHz, 47 kΩ load). Stage 1 carries the 3180/318 µs shelf in its feedback, "
            "a passive RC gives 75 µs, stage 2 adds flat gain. Accurate and quiet; the split keeps stage 1 from "
            "overloading at high frequencies.")

    def __init__(self, a):
        super().__init__()
        self.a = a
        target = 10 ** (a.gain / 20)
        # stage 1: non-inverting, Zf = Rb + (Ra || C1), to ground through Rg + Cg
        c1 = self.part("C108", a.c1, "F", "RIAA 3180 µs", "film or C0G, 1-2 %")
        ra_x = 3180e-6 / c1
        sum_gb = ra_x / 9  # Rg + Rb so that the zero lands at 318 µs (includes the non-inverting '1 +')
        # stage 1 gain at 1 kHz; the rest is stage 2. Stage 1 needs ~20 dB more at 20 Hz (the 3180/318 shelf), so
        # its loop gain there decides the low-frequency RIAA accuracy.
        s1_db = a.stage1 if a.stage1 is not None else a.gain - 24
        s1_target = max(10 ** (s1_db / 20), 4.0)

        def s1_gain(rg):
            rb = sum_gb - rg
            w = 2 * math.pi * 1000
            zf = rb + ra_x / complex(1, w * ra_x * c1)
            return abs(1 + zf / rg)

        lo, hi = 1.0, sum_gb * 0.95
        for _ in range(80):
            mid = math.sqrt(lo * hi)
            lo, hi = (mid, hi) if s1_gain(mid) > s1_target else (lo, mid)
        rg_x = lo
        ra = self.part("R112", snap(ra_x, E96), "Ω", "RIAA 3180 µs", "1 % metal film")
        rg = self.part("R114", snap(rg_x, E96), "Ω", "stage 1 gain", "1 %")
        rb = self.part("R113", snap(sum_gb - rg_x, E96), "Ω", "RIAA 318 µs", "1 %")
        cg = self.part("C109", snap_up(1 / (2 * math.pi * 1.0 * rg), E3), "F", "stage 1 DC gain = 1", "electrolytic")
        # 75 µs, then stage 2
        c3 = self.part("C111", a.c3, "F", "RIAA 75 µs", "film or C0G, 1-2 %")
        r3 = self.part("R116", snap(75e-6 / c3, E96), "Ω", "RIAA 75 µs", "1 %")
        w = 2 * math.pi * 1000
        g1 = abs(1 + (rb + ra / complex(1, w * ra * c1)) / rg)
        g75 = abs(1 / complex(1, w * r3 * c3))
        g2 = max(target / (g1 * g75), 1.0)
        r2g = self.part("R214", 1e3, "Ω", "stage 2 gain", "1 %")
        r2f = self.part("R212", snap(max((g2 - 1) * r2g, 1.0), E96), "Ω", "stage 2 gain", "1 %")
        c2g = self.part("C209", snap_up(1 / (2 * math.pi * 1.0 * r2g), E3), "F", "stage 2 DC gain = 1", "electrolytic")
        self.part("R101", a.load, "Ω", "cartridge load", "")
        self.part("C101", a.cload, "F", "cartridge load (plus cable)", "C0G")
        self.part("C102", 2.2e-6, "F", "input coupling", "film")
        self.part("R102", 1e6, "Ω", "input bias", "")
        self.part("C210", 22e-6, "F", "output coupling", "electrolytic")
        self.part("R216", 100, "Ω", "output", "")
        self.v = dict(c1=c1, ra=ra, rb=rb, rg=rg, cg=cg, c3=c3, r3=r3, r2g=r2g, r2f=r2f, c2g=c2g)
        self.nominal_in = a.level  # V rms at 1 kHz
        self.headroom_ref = "input"

    def netlist(self, amp: str, mode: str) -> str:
        v, a = self.v, self.a
        if mode == "noise":  # cartridge as a source: coil resistance + inductance
            src = (f"Vs s 0 DC 0 AC 1 SIN(0 1 1k)\nRcart s sl {spice(a.cart_r)}\nLcart sl in {spice(a.cart_l)}\n")
        else:
            src = "Vs in 0 DC 0 AC 1 SIN(0 {AMP} {FREQ})\n"
        return f"""{src}R101 in 0 {spice(a.load)}
C101 in 0 {spice(a.cload)}
C102 in in1 2.2u
R102 in1 0 1Meg
X1 in1 fb1 o1 vp vm 0 {amp}
R112 fb1 x1 {spice(v['ra'])}
C108 fb1 x1 {spice(v['c1'])}
R113 x1 o1 {spice(v['rb'])}
R114 fb1 g1 {spice(v['rg'])}
C109 g1 0 {spice(v['cg'])}
R116 o1 i2 {spice(v['r3'])}
C111 i2 0 {spice(v['c3'])}
X2 i2 fb2 o2 vp vm 0 {amp}
R212 o2 fb2 {spice(v['r2f'])}
R214 fb2 g2 {spice(v['r2g'])}
C209 g2 0 {spice(v['c2g'])}
C210 o2 o3 22u
R216 o3 out 100
RL out 0 10k
"""

    def ideal_db(self, f):
        return riaa_db(f) - riaa_db(1000)


class MicPre(Design):
    name = "micpre"
    title = "Transformer-coupled mic preamp (1:n input transformer + non-inverting gain stage, 2520 style)"
    when = ("Dynamic and condenser mics (phantom power through 6.81 kΩ). The transformer gives noiseless voltage "
            "gain and galvanic isolation; the amp adds the rest. The classic console channel with a 2520 module. "
            "A discrete op-amp keeps 20 kHz up to about 40 dB in one stage: above that, a higher ratio or a second stage.")

    def __init__(self, a):
        super().__init__()
        self.a = a
        n = a.ratio
        if a.term is None:  # about 10x the source impedance seen through the transformer
            a.term = snap(10 * a.rs * n ** 2, E12)
        # voltage gain of the transformer under load: source + winding resistance against the termination
        # (reflected to the primary) and the phantom resistors
        r_load = a.term / n ** 2
        if a.phantom:
            r_load = 1 / (1 / r_load + 1 / 13.62e3)
        g_t = n * r_load / (r_load + a.rs + 30 + 30)
        ga = max(10 ** (a.gain / 20) / g_t, 1.0)
        self.stage_db = db(ga)
        rf = self.part("R5", a.rf, "Ω", "gain (feedback)", "1 %")
        rg = self.part("R6", snap(rf / max(ga - 1, 1e-3), E96), "Ω", "gain (to ground)", "1 %; a switch in a real build")
        cg = self.part("C3", snap_up(1 / (2 * math.pi * 3.0 * rg), E3), "F", "DC gain = 1", "electrolytic")
        self.part("T1", n, "", "input transformer 1:n", f"Lp {eng(a.lp, 'H')}, linear model")
        self.part("R3", a.term, "Ω", "secondary termination", "sets HF damping with the transformer")
        self.part("R1, R2", 6.81e3, "Ω", "phantom feed", "0.1 % matched for CMRR")
        self.part("C4", 47e-6, "F", "output coupling", "electrolytic")
        self.part("R7", 47, "Ω", "output", "")
        self.v = dict(rf=rf, rg=rg, cg=cg)
        self.nominal_in = a.level
        self.headroom_ref = "output"

    def netlist(self, amp: str, mode: str) -> str:
        v, a = self.v, self.a
        lp = a.lp
        ls = lp * a.ratio ** 2
        src = "Vs a b DC 0 AC 1 SIN(0 {AMP} {FREQ})\n" if mode != "noise" else "Vs a b DC 0 AC 1 SIN(0 1 1k)\n"
        phantom = "V48 p48 0 48\nR1 p48 hot 6.81k\nR2 p48 cold 6.81k\n" if a.phantom else ""
        return f"""{src}Rsa a hot {spice(a.rs / 2)}
Rsb b cold {spice(a.rs / 2)}
Rleak b 0 100Meg
{phantom}Rp hot tp 30
Lp tp cold {spice(lp)}
Lsec ts 0 {spice(ls)}
Rsw ts sec {spice(30 * a.ratio ** 2)}
K1 Lp Lsec 0.99995
Cw sec 0 100p
R3 sec 0 {spice(a.term)}
X1 sec fb o1 vp vm 0 {amp}
R5 o1 fb {spice(v['rf'])}
R6 fb g {spice(v['rg'])}
C3 g 0 {spice(v['cg'])}
C4 o1 o2 47u
R7 o2 out 47
RL out 0 10k
"""

    def ideal_db(self, f):
        return 0.0


TOPOLOGIES = {"phono": Phono, "micpre": MicPre}


# --------------------------------------------------------------------------------------------- ngspice

def ngspice(netlist: str, workdir: Path, name: str) -> str:
    path = workdir / f"{name}.cir"
    path.write_text(netlist)
    r = subprocess.run(["ngspice", "-b", path.name], cwd=workdir, capture_output=True, text=True, timeout=600)
    out = r.stdout + r.stderr
    if "error" in out.lower() and "Fourier" not in out and "=" not in out:
        raise RuntimeError(out[-2000:])
    return out


def values(out: str) -> dict:
    res = {}
    for m in re.finditer(r"^\s*(-?[A-Za-z_][\w()\-]*)\s*=\s*([-+0-9.eE]+)", out, re.M):
        try:
            res[m.group(1).lower()] = float(m.group(2))
        except ValueError:
            pass
    return res


def header(design, amp_key, supply):
    sub, libs, _ = AMPS[amp_key]
    inc = "\n".join(f".include {l}" for l in libs)
    return sub, f"* audio-circuit-lab: {design.title} / {AMPS[amp_key][2]}\n{inc}\nVP vp 0 {supply}\nVM vm 0 -{supply}\n"


def solve(a, b):
    """Gaussian elimination with partial pivoting (keeps the script free of numpy)."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[piv] = m[piv], m[c]
        for r in range(c + 1, n):
            f = m[r][c] / m[c][c]
            for k in range(c, n + 1):
                m[r][k] -= f * m[c][k]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (m[r][n] - sum(m[r][k] * x[k] for k in range(r + 1, n))) / m[r][r]
    return x


def harmonics(t, v, freq, n_h=9):
    """Least-squares fit of DC + slow drift (cubic) + harmonics 1..n_h. The drift term soaks up the settling of
    coupling capacitors, which would otherwise leak into every harmonic. Returns THD %, fundamental rms, H2-H5 dB."""
    t0, span = t[0], (t[-1] - t[0]) or 1.0
    rows = []
    for ti in t:
        x = (ti - t0) / span
        r = [1.0, x, x * x, x ** 3]
        w = 2 * math.pi * freq * ti
        for k in range(1, n_h + 1):
            r += [math.cos(k * w), math.sin(k * w)]
        rows.append(r)
    n = len(rows[0])
    ata = [[sum(rw[i] * rw[j] for rw in rows) for j in range(n)] for i in range(n)]
    atb = [sum(rw[i] * vi for rw, vi in zip(rows, v)) for i in range(n)]
    c = solve(ata, atb)
    amps = [math.hypot(c[4 + 2 * (k - 1)], c[5 + 2 * (k - 1)]) for k in range(1, n_h + 1)]
    fund = amps[0] or 1e-30
    thd_pct = 100 * math.sqrt(sum(x * x for x in amps[1:])) / fund
    return thd_pct, fund / math.sqrt(2), {k: db(amps[k - 1] / fund) for k in range(2, 6)}


def measure(design, amp_key: str, supply: float, work: Path) -> dict:
    sub, head = header(design, amp_key, supply)
    for lib in AMPS[amp_key][1]:
        shutil.copy(MODELS / lib, work / lib)
    body = design.netlist(sub, "ac").replace("{AMP}", "0").replace("{FREQ}", "1k")
    out = ngspice(head + body + """
.control
op
let ivp = -i(VP)
print ivp
print v(o1)
ac dec 40 2 200k
let gdb = vdb(out)
wrdata ac.dat gdb
meas ac g1k find gdb at=1000
.endc
.end
""", work, "ac")
    r = values(out)
    res = {"supply_ma": 1000 * max(r.get("ivp", 0), 0), "dc_out_mv": 1000 * r.get("v(o1)", 0)}
    g1k = r.get("g1k")
    if g1k is None:
        raise RuntimeError("AC analysis failed:\n" + out[-1500:])
    res["gain_1k_db"] = g1k
    f, g = [], []
    for line in (work / "ac.dat").read_text().split("\n"):
        p = line.split()
        if len(p) >= 2:
            f.append(float(p[0]))
            g.append(float(p[-1]))
    res["_ac"] = (f, g)
    rel = [(fi, gi - g1k) for fi, gi in zip(f, g)]
    err = [(fi, d - design.ideal_db(fi)) for fi, d in rel if 20 <= fi <= 20000]
    res["err_20_20k_db"] = (max(e for _, e in err), min(e for _, e in err))
    below = [fi for fi, d in rel if fi < 1000 and d - design.ideal_db(fi) < -3]
    above = [fi for fi, d in rel if fi > 1000 and d - design.ideal_db(fi) < -3]
    res["f_low_3db"] = max(below) if below else None
    res["f_high_3db"] = min(above) if above else None

    # noise, 20 Hz - 20 kHz, unweighted
    out = ngspice(head + design.netlist(sub, "noise") + """
.control
noise v(out) Vs dec 20 20 20k
setplot noise2
print inoise_total onoise_total
.endc
.end
""", work, "noise")
    r = values(out)
    res["noise_in_uv"] = 1e6 * r.get("inoise_total", float("nan"))
    res["noise_out_uv"] = 1e6 * r.get("onoise_total", float("nan"))

    def thd(vin_rms, freq=1000.0):
        amp = vin_rms * math.sqrt(2)
        per = 1 / freq
        n_settle = 40
        body = design.netlist(sub, "tran").replace("{AMP}", spice(amp)).replace("{FREQ}", spice(freq))
        o = ngspice(head + body + f"""
.options reltol=1e-6 abstol=1e-13 vntol=1e-9 method=gear
.control
tran {spice(per / 1000)} {spice(per * n_settle)} {spice(per * (n_settle - 4))} {spice(per / 1000)}
linearize v(out)
wrdata tran.dat v(out)
.endc
.end
""", work, "tran")
        dat = work / "tran.dat"
        if not dat.exists():
            raise RuntimeError("transient failed:\n" + o[-1500:])
        t_, v_ = [], []
        for line in dat.read_text().split("\n"):
            p = line.split()
            if len(p) >= 2:
                t_.append(float(p[0]))
                v_.append(float(p[-1]))
        return harmonics(t_, v_, freq)

    t, vout, h = thd(design.nominal_in)
    res["nominal_in_mv"] = 1000 * design.nominal_in
    res["nominal_out_dbu"] = dbu(vout)
    res["thd_nominal_pct"], res["harmonics_nominal_db"] = t, h
    if design.name == "micpre":  # +4 dBu out is the working level
        t4, v4, h4 = thd(design.nominal_in * 0.7746 * 10 ** (4 / 20) / max(vout, 1e-9))
        res["thd_plus4_pct"], res["harmonics_plus4_db"] = t4, h4
    # overload: input at 1 kHz where THD reaches 1 %
    lo, hi = design.nominal_in, design.nominal_in * 1000
    while hi / lo > 1.03:
        mid = math.sqrt(lo * hi)
        t, v_, _ = thd(mid)
        lo, hi = (mid, hi) if t < 1.0 else (lo, mid)
    _, vclip, _ = thd(lo)
    res["clip_in_mv"] = 1000 * lo
    res["clip_out_dbu"] = dbu(vclip)
    res["headroom_db"] = db(lo / design.nominal_in)
    return res


# --------------------------------------------------------------------------------------------- report

def plot(results: dict, design, path: Path) -> bool:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False
    rows = 2 if design.name == "phono" else 1
    fig, axes = plt.subplots(rows, 1, figsize=(8, 3.2 * rows + 0.6), sharex=True)
    axes = axes if rows > 1 else [axes]
    for key, r in results.items():
        f, g = r["_ac"]
        axes[0].semilogx(f, g, label=AMPS[key][2].split(",")[0])
        if rows > 1:
            g1k = r["gain_1k_db"]
            axes[1].semilogx(f, [gi - g1k - design.ideal_db(fi) for fi, gi in zip(f, g)])
    axes[0].set_ylabel("gain (dB)")
    axes[0].set_title(design.title, fontsize=10)
    axes[0].grid(True, which="both", alpha=0.3)
    axes[0].legend(fontsize=8)
    if rows > 1:
        axes[1].set_ylabel("RIAA error (dB)")
        axes[1].set_ylim(-1, 1)
        axes[1].grid(True, which="both", alpha=0.3)
    axes[-1].set_xlim(10, 100e3)
    axes[-1].set_xlabel("frequency (Hz)")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return True


def fmt_h(h: dict) -> str:
    return ", ".join(f"H{k} {v:.0f}" for k, v in sorted(h.items())) + " dB"


def report(design, results: dict, a) -> str:
    L = [f"# {design.title}", "", design.when, ""]
    L += ["## Results (ngspice)", ""]
    keys = list(results)
    L.append("| | " + " | ".join(AMPS[k][2].split(",")[0] for k in keys) + " |")
    L.append("|---|" + "---|" * len(keys))

    def row(label, fn):
        L.append(f"| {label} | " + " | ".join(fn(results[k], k) for k in keys) + " |")

    row("Gain at 1 kHz", lambda r, k: f"{r['gain_1k_db']:.1f} dB")
    if design.name == "phono":
        row("RIAA error 20 Hz–20 kHz", lambda r, k: f"{r['err_20_20k_db'][0]:+.2f} / {r['err_20_20k_db'][1]:+.2f} dB")
        row("−3 dB (low, against RIAA)", lambda r, k: f"{r['f_low_3db']:.1f} Hz" if r["f_low_3db"] else "below 2 Hz")
        row(f"Overload at 1 kHz (THD 1 %)", lambda r, k: f"{r['clip_in_mv']:.0f} mV in ({r['headroom_db']:.0f} dB over "
                                                      f"{1000 * design.nominal_in:.0f} mV)")
        row(f"Noise at the output, 20 Hz–20 kHz", lambda r, k: f"{dbu(r['noise_out_uv'] * 1e-6):.1f} dBu")
        row(f"S/N re {1000 * design.nominal_in:.0f} mV at 1 kHz (unweighted, cartridge "
            f"{eng(a.cart_r, 'Ω')} + {eng(a.cart_l, 'H')})",
            lambda r, k: f"{r['nominal_out_dbu'] - dbu(r['noise_out_uv'] * 1e-6):.1f} dB")
        row(f"THD at {1000 * design.nominal_in:.0f} mV, 1 kHz", lambda r, k: thd_cell(r["thd_nominal_pct"], r["harmonics_nominal_db"], k))
    else:
        row("Bandwidth (−3 dB)", lambda r, k: f"{r['f_low_3db'] or 0:.1f} Hz – " +
            (f"{r['f_high_3db'] / 1000:.0f} kHz" if r["f_high_3db"] else "> 200 kHz"))
        row("Flatness 20 Hz–20 kHz", lambda r, k: f"{r['err_20_20k_db'][0]:+.2f} / {r['err_20_20k_db'][1]:+.2f} dB")
        floor = dbu(math.sqrt(4 * KT * a.rs * 19980))
        row(f"EIN, {eng(a.rs, 'Ω')} source, 20 Hz–20 kHz", lambda r, k: f"{dbu(r['noise_in_uv'] * 1e-6):.1f} dBu "
            f"(NF {dbu(r['noise_in_uv'] * 1e-6) - floor:.1f} dB)")
        row("THD at +4 dBu out, 1 kHz", lambda r, k: thd_cell(r["thd_plus4_pct"], r["harmonics_plus4_db"], k))
        row("Max output at 1 kHz (THD 1 %)", lambda r, k: f"{r['clip_out_dbu']:+.1f} dBu")
    if design.name == "phono":
        bad = [k for k in keys if min(results[k]["err_20_20k_db"]) < -0.15]
        if bad:
            L.append("")
            L.append("Low-frequency RIAA error above 0.15 dB with " + ", ".join(AMPS[k][2].split(",")[0] for k in bad) +
                     ": stage 1 needs about 20 dB more gain at 20 Hz than at 1 kHz, and the amp's open-loop gain "
                     "runs short there. Lower stage 1 (--stage1) and let stage 2 make up the gain.")
            L.append("")
    if design.name == "micpre":
        narrow = [k for k in keys if results[k]["f_high_3db"] and results[k]["f_high_3db"] < 20000]
        if narrow:
            L += ["", f"Bandwidth below 20 kHz with " + ", ".join(AMPS[k][2].split(",")[0] for k in narrow) +
                  f": the amplifier stage runs at {design.stage_db:.0f} dB and its loop gain runs out at 20 kHz. "
                  "Keep the stage at about 40 dB or less: a higher transformer ratio (--ratio) for the same total "
                  "gain, or a second gain stage for more.", ""]
    row("Supply current per rail", lambda r, k: f"{r['supply_ma']:.1f} mA (±{a.supply:g} V)")
    L += ["", "![Response](response.png)", "", "## Parts", "", "| Ref | Value | Role | Note |", "|---|---|---|---|"]
    for ref, val, unit, role, note in design.parts:
        L.append(f"| {ref} | {eng(val, unit) if unit else f'1:{val:g}'} | {role} | {note} |")
    L += ["", "## How far to trust these numbers", "",
          "- Gain, frequency response, RIAA accuracy, noise, clipping and supply current come straight from the "
          "simulation and are reliable for the circuit as drawn with ideal-value parts.",
          "- THD is meaningful for transistor-level models (Red Robin). The IC models are behavioural: they show "
          "slew limiting and clipping but not the IC's own distortion; use the maker's model for that.",
          "- Resistors are snapped to E96 and film capacitors are the nominal values given; real tolerances move "
          "the RIAA curve (use 1 % resistors and 1-2 % capacitors, or measure and match).",
          "- The transformer is a linear model (no core distortion or saturation at low frequency).",
          "- Simulated, not measured. Build it and measure before relying on it."]
    return "\n".join(L) + "\n"


def thd_cell(t, h, k):
    if k not in TRANSISTOR_LEVEL:
        return "not modelled (behavioural model)"
    shown = {k: v for k, v in h.items() if v > -140}
    return f"{t:.2g} %" + (f" ({fmt_h(shown)})" if shown else " (all harmonics below −140 dB)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list topologies and amplifier models")

    def common(p):
        p.add_argument("--amp", choices=list(AMPS), default="redrobin")
        p.add_argument("--compare", action="store_true", help="run every amplifier model and compare")
        p.add_argument("--supply", type=float, default=15.0, help="± supply in volts (default 15)")
        p.add_argument("--out", help="output folder")

    p = sub.add_parser("phono", help=Phono.title)
    p.add_argument("--gain", type=float, default=40.0, help="gain at 1 kHz in dB (default 40)")
    p.add_argument("--level", type=float, default=5e-3, help="nominal input, V rms at 1 kHz (default 0.005)")
    p.add_argument("--load", type=float, default=47e3, help="cartridge load resistance (default 47k)")
    p.add_argument("--cload", type=float, default=100e-12, help="load capacitance incl. cable (default 100p)")
    p.add_argument("--cart-r", type=float, default=600.0, help="cartridge coil resistance for noise (default 600)")
    p.add_argument("--cart-l", type=float, default=0.5, help="cartridge inductance for noise (default 0.5 H)")
    p.add_argument("--stage1", type=float, help="stage 1 gain at 1 kHz in dB (default: gain - 24)")
    p.add_argument("--c1", type=float, default=100e-9, help="RIAA 3180 µs capacitor (default 100n)")
    p.add_argument("--c3", type=float, default=10e-9, help="RIAA 75 µs capacitor (default 10n)")
    common(p)
    p = sub.add_parser("micpre", help=MicPre.title)
    p.add_argument("--gain", type=float, default=50.0, help="total gain in dB (default 50)")
    p.add_argument("--ratio", type=float, default=2.0, help="transformer turns ratio 1:n (default 2)")
    p.add_argument("--lp", type=float, default=10.0, help="primary inductance in H (default 10)")
    p.add_argument("--term", type=float, help="secondary termination (default: about 10 x rs x n², E12)")
    p.add_argument("--rf", type=float, default=10e3, help="feedback resistor (default 10k)")
    p.add_argument("--rs", type=float, default=150.0, help="mic source impedance (default 150)")
    p.add_argument("--level", type=float, default=2e-3, help="nominal input, V rms (default 0.002 = -52 dBu)")
    p.add_argument("--no-phantom", dest="phantom", action="store_false")
    common(p)
    a = ap.parse_args(argv)

    if a.cmd == "list":
        for k, t in TOPOLOGIES.items():
            print(f"{k:8} {t.title}\n         {t.when}\n")
        print("amplifiers (--amp):")
        for k, (_, _, d) in AMPS.items():
            print(f"  {k:9} {d}")
        return 0
    if not shutil.which("ngspice"):
        print("ngspice not found: install it (macOS: brew install ngspice; Debian/Ubuntu: apt install ngspice; "
              "Windows: ngspice.sourceforge.io) and run again.", file=sys.stderr)
        return 2

    design = TOPOLOGIES[a.cmd](a)
    amps = list(AMPS) if a.compare else [a.amp]
    out = Path(a.out or f"lab-out/{a.cmd}-{'compare' if a.compare else a.amp}")
    out.mkdir(parents=True, exist_ok=True)
    results = {}
    for k in amps:
        with tempfile.TemporaryDirectory(prefix="acl_") as d:
            print(f"simulating {design.name} with {k} ...", file=sys.stderr)
            results[k] = measure(design, k, a.supply, Path(d))
    # a netlist that runs as is: the first amp, with its models copied next to it
    sub_, head = header(design, amps[0], a.supply)
    for lib in AMPS[amps[0]][1]:
        shutil.copy(MODELS / lib, out / lib)
    (out / "circuit.cir").write_text(head + design.netlist(sub_, "ac").replace("{AMP}", spice(design.nominal_in * 1.4142))
                                     .replace("{FREQ}", "1k") + "\n.control\nac dec 40 10 100k\nplot vdb(out)\n.endc\n.end\n")
    has_plot = plot(results, design, out / "response.png")
    md = report(design, results, a)
    if not has_plot:
        md = md.replace("![Response](response.png)", "(install matplotlib for response.png)")
    (out / "report.md").write_text(md)
    clean = {k: {kk: vv for kk, vv in r.items() if not kk.startswith("_")} for k, r in results.items()}
    (out / "results.json").write_text(json.dumps({"topology": design.name, "args": vars(a), "results": clean,
                                                  "parts": design.parts}, indent=2, ensure_ascii=False, default=str))
    print(md)
    print(f"written to {out}/", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
