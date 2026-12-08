"""hv-tubes: clearances for high-voltage nets (IPC-2221B) on the PCB."""
from __future__ import annotations

import fnmatch
import math

from . import Finding, check
from ..netlist import rail_voltage
from ..pcb import Segment, seg_seg_dist

# IPC-2221B table 6-1, minimum spacing (mm) by peak voltage between conductors.
#   B2: external conductors, uncoated, sea level to 3050 m
#   B4: external conductors with permanent polymer coating (solder mask counts only if specified as such)
#   A6: external component lead/termination, with conformal coating
IPC2221B = {
    "B2": [(15, 0.1), (30, 0.1), (50, 0.6), (100, 0.6), (150, 0.6), (170, 1.25), (250, 1.25), (300, 1.25), (500, 2.5)],
    "B4": [(15, 0.05), (30, 0.05), (50, 0.13), (100, 0.13), (150, 0.4), (170, 0.4), (250, 0.4), (300, 0.4), (500, 0.8)],
    "A6": [(15, 0.13), (30, 0.13), (50, 0.13), (100, 0.13), (150, 0.4), (170, 0.4), (250, 0.4), (300, 0.4), (500, 0.8)],
}
PER_V_ABOVE_500 = {"B2": 0.005, "B4": 0.00305, "A6": 0.00305}


def ipc_spacing(volts: float, table: str = "B2") -> float:
    rows = IPC2221B[table]
    for vmax, mm in rows:
        if volts <= vmax:
            return mm
    return rows[-1][1] + (volts - 500) * PER_V_ABOVE_500[table]


def _hv_nets(p):
    out = {}
    for name in (p.board_nets() if hasattr(p, "board_nets") else {pd.net for f in p.board.footprints.values() for pd in f.pads}):
        if not name:
            continue
        v = None
        for pat, volts in p.config.hv.items():
            if fnmatch.fnmatchcase(name, pat) or fnmatch.fnmatchcase(name.rsplit("/", 1)[-1], pat):
                v = float(volts)
                break
        if v is None:
            rv = rail_voltage(name)
            v = rv if rv and rv > 60 else None
        if v:
            out[name] = v
    return out


def _items(board):
    """Copper items as (net, layers, kind, geometry)."""
    for f in board.footprints.values():
        for pd in f.pads:
            if not pd.net:
                continue
            x0, y0, x1, y1 = pd.bbox()
            layers = board.copper_layers if any(l.startswith("*") for l in pd.layers) else [l for l in pd.layers if l.endswith(".Cu")]
            yield pd.net, set(layers), "pad", (x0, y0, x1, y1), f"{f.ref}.{pd.number}"
    for s in board.segments:
        yield s.net, {s.layer}, "seg", s, "track"
    for v in board.vias:
        r = v.size / 2
        yield v.net, set(board.copper_layers), "pad", (v.x - r, v.y - r, v.x + r, v.y + r), "via"


def _gap(a, b) -> float:
    ka, ga = a[2], a[3]
    kb, gb = b[2], b[3]
    if ka == "seg" and kb == "seg":
        return seg_seg_dist(ga, gb) - ga.width / 2 - gb.width / 2
    if ka == "pad" and kb == "pad":
        dx = max(0.0, max(ga[0], gb[0]) - min(ga[2], gb[2]))
        dy = max(0.0, max(ga[1], gb[1]) - min(ga[3], gb[3]))
        return math.hypot(dx, dy)
    s, r = (ga, gb) if ka == "seg" else (gb, ga)
    edges = [Segment(r[0], r[1], r[2], r[1], 0, "", ""), Segment(r[2], r[1], r[2], r[3], 0, "", ""),
             Segment(r[2], r[3], r[0], r[3], 0, "", ""), Segment(r[0], r[3], r[0], r[1], 0, "", "")]
    inside = r[0] <= s.x0 <= r[2] and r[1] <= s.y0 <= r[3]
    return 0.0 if inside else min(seg_seg_dist(s, e) for e in edges) - s.width / 2


@check("HV-001", "hv-tubes", "required", needs=("pcb",))
def hv_clearance(p):
    """Copper spacing around high-voltage nets per IPC-2221B (table and margin configurable)."""
    table = str(p.config.param("hv_table", "B4"))
    margin = float(p.config.param("hv_margin", 2.0))
    hv = _hv_nets(p)
    if not hv:
        return
    items = list(_items(p.board))
    worst = {}
    for a in items:
        va = hv.get(a[0])
        if va is None:
            continue
        for b in items:
            if b[0] == a[0] or not (a[1] & b[1]):
                continue
            vb = hv.get(b[0], 0.0)
            if vb > va or (vb == va and b[0] < a[0]):
                continue  # each pair once, from the higher-voltage side
            ab = [a, b]
            bb_a = ab[0][3] if ab[0][2] == "pad" else (min(a[3].x0, a[3].x1), min(a[3].y0, a[3].y1), max(a[3].x0, a[3].x1), max(a[3].y0, a[3].y1))
            bb_b = ab[1][3] if ab[1][2] == "pad" else (min(b[3].x0, b[3].x1), min(b[3].y0, b[3].y1), max(b[3].x0, b[3].x1), max(b[3].y0, b[3].y1))
            if max(bb_a[0], bb_b[0]) - min(bb_a[2], bb_b[2]) > 5 or max(bb_a[1], bb_b[1]) - min(bb_a[3], bb_b[3]) > 5:
                continue
            g = _gap(a, b)
            need = ipc_spacing(abs(va - vb) if vb else va, table)
            key = tuple(sorted((a[0], b[0])))
            if g < need * margin and (key not in worst or g < worst[key][0]):
                worst[key] = (g, need, a, b, abs(va - vb) if vb else va)
    for (n1, n2), (g, need, a, b, volts) in sorted(worst.items(), key=lambda kv: kv[1][0] - kv[1][1]):
        sev = "error" if g < need else "warning"
        where = None
        if a[2] == "pad":
            where = ((a[3][0] + a[3][2]) / 2, (a[3][1] + a[3][3]) / 2)
        yield Finding("", f"{n1} ↔ {n2}: {g:.2f} mm at {volts:g} V ({a[4]} / {b[4]}); IPC-2221B {table} asks "
                          f"{need:g} mm, target ×{margin:g} = {need * margin:g} mm", nets=[n1, n2], where=where, severity=sev)
