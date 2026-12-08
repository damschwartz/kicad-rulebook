"""core: schematic and PCB checks that apply to any board."""
from __future__ import annotations

import fnmatch
import re
from collections import defaultdict

from . import Finding, check
from ._util import is_connector, is_nettie, is_testpoint, short


@check("SCH-009", "core", "required")
def local_labels_across_sheets(p):
    """A local label with the same name on two sheets does not connect them."""
    n = p.netlist
    by_leaf = defaultdict(list)
    for net in n.nets.values():
        if net.unnamed or not net.name.startswith("/") or net.name.count("/") < 2:
            continue
        by_leaf[net.leaf].append(net.name)
    globals_ = {net.name for net in n.nets.values() if not net.name.startswith("/")}
    for leaf, names in sorted(by_leaf.items()):
        sheets = {x.rsplit("/", 1)[0] for x in names}
        if len(sheets) > 1:
            yield Finding("", f"net '{leaf}' exists as separate local nets on {len(sheets)} sheets ({short(names, 4)}): "
                              "if they should be one net, use a global label", nets=names)
        elif leaf in globals_:
            yield Finding("", f"local net '{names[0]}' has the same name as global net '{leaf}' but is not connected to it",
                          nets=[names[0], leaf])


@check("SCH-016", "core", "recommended")
def references(p):
    """References annotated, and new parts inside the declared free range."""
    n = p.netlist
    bad = [r for r in n.components if "?" in r]
    if bad:
        yield Finding("", f"{len(bad)} unannotated reference(s): {short(bad)}", refs=bad, severity="error")
    rng = p.config.refs_range
    if rng:
        keep = set()
        for item in (p.config.params.get("refs_keep") or []):
            m = re.match(r"([A-Z]+)(\d+)-(?:[A-Z]+)?(\d+)$", item)
            if m:
                keep |= {f"{m.group(1)}{i}" for i in range(int(m.group(2)), int(m.group(3)) + 1)}
            else:
                keep.add(item)
        out = [c.ref for c in n.components.values() if c.number is not None and not (rng[0] <= c.number <= rng[1])
               and c.ref not in keep and not c.ref.startswith("#")]
        if out and p.config.params.get("refs_keep") is not None:
            yield Finding("", f"{len(out)} reference(s) outside the range {rng[0]}–{rng[1]} and not in refs_keep: {short(out)}",
                          refs=out)


@check("FP-008", "core", "required")
def missing_footprints(p):
    """Every symbol that goes on the board has a footprint."""
    miss = [c.ref for c in p.netlist.components.values() if not c.footprint and not c.exclude_from_board and not c.ref.startswith("#")]
    if miss:
        yield Finding("", f"{len(miss)} symbol(s) without footprint: {short(miss)}", refs=miss)


@check("SCH-011", "core", "required")
def shorted_two_terminal(p):
    """A 2-terminal part with both pins on the same net (e.g. a wire drawn across its pins)."""
    n = p.netlist
    for c in n.components.values():
        if is_nettie(c) or is_testpoint(c) or c.prefix in ("JP", "SW", "H", "MH", "FID") or is_connector(c):
            continue
        pins = n.pins_of(c.ref)
        if len(pins) == 2:
            a, b = list(pins.values())
            if a is b and not a.unnamed:
                rule = "PWR-002" if c.prefix in ("C", "CP") else ""
                yield Finding(rule, f"{c.ref} ({c.value}) has both pins on net '{a.name}': it does nothing. "
                                    "Check for a wire drawn across its pins", refs=[c.ref], nets=[a.name])


@check("CORE-011", "core", "required")
def netclass_patterns_unused(p):
    """Net-class assignments by name that match no net (silently dropped after a net was renamed)."""
    pats = (p.pro_settings.get("net_settings") or {}).get("netclass_patterns") or []
    names = list(p.netlist.nets)
    for item in pats:
        pat, cls = item.get("pattern", ""), item.get("netclass", "")
        if not pat:
            continue
        if any(fnmatch.fnmatchcase(x, pat) or fnmatch.fnmatchcase(x.rsplit("/", 1)[-1], pat) for x in names):
            continue
        try:
            if any(re.fullmatch(pat, x) for x in names):
                continue
        except re.error:
            pass
        yield Finding("", severity="warning", message=f"net-class pattern '{pat}' → {cls} matches no net on this board. If the net exists, it was "
                          "probably renamed (unlabelled nets become Net-(Q1-D)…): give it a label", nets=[pat])


@check("SCH-019", "core", "required")
def diode_on_sot23(p):
    """Generic diode symbol on a SOT-23/SOD footprint: pin numbering often differs (BAT54 incident)."""
    for c in p.netlist.components.values():
        fp = c.footprint.split(":")[-1]
        if c.prefix == "D" and c.part in ("D", "D_Schottky", "D_Small", "D_Schottky_Small", "D_Zener") and \
                fp.startswith(("SOT-23", "SOT-323", "SC-70")):
            yield Finding("", f"{c.ref} ({c.value}) uses generic symbol {c.libid} (1=K, 2=A) on {fp}: SOT-23 diodes "
                              "usually have 1=A, 3=K. Use the part's own symbol or check the datasheet", refs=[c.ref])


@check("SCH-019", "core", "required", needs=("sch", "pcb"))
def symbol_pins_without_pads(p):
    """Symbol pin numbers that do not exist in the footprint."""
    b = p.board
    for c in p.netlist.components.values():
        fp = b.get(c.ref)
        if fp is None or not fp.pads:
            continue
        pads = {pd.number for pd in fp.pads}
        pins = {nd.pin for nd in p.netlist.nodes_of(c.ref)}
        missing = sorted(pins - pads)
        if missing:
            yield Finding("", f"{c.ref}: symbol pin(s) {', '.join(missing)} have no pad in {fp.name}", refs=[c.ref])


@check("SCH-015", "core", "required", needs=("pcb",))
def visible_aux_fields(p):
    """Auxiliary symbol fields (Sim.*, MPN, ...) visible on the silkscreen."""
    for fp in p.board.footprints.values():
        for t in fp.texts:
            if t.layer.endswith("SilkS") and not t.hidden and t.name not in ("Reference", "Value", "reference", "value", "user") \
                    and t.text and not t.text.startswith("${"):
                yield Finding("", f"{fp.ref}: field '{t.name}' = '{t.text}' is visible on {t.layer}", refs=[fp.ref],
                              where=(t.x, t.y))


@check("PCB-020", "core", "recommended", needs=("pcb",))
def silk_text_size(p):
    """Silkscreen text at least 0.8 mm high (1.0 for the ID block) with a 0.15 mm stroke."""
    hmin = float(p.config.param("silk_min_height_mm", 0.8))
    tmin = float(p.config.param("silk_min_stroke_mm", 0.15))
    small = []
    texts = list(p.board.texts) + [t for f in p.board.footprints.values() for t in f.texts]
    for t in texts:
        if t.layer.endswith("SilkS") and not t.hidden and t.text and (t.height < hmin - 1e-6 or t.thickness < tmin - 1e-6):
            small.append(t)
    if small:
        ex = short([f"{t.owner or 'board'}:{t.text[:12]} {t.height:g}/{t.thickness:g}" for t in small], 6)
        yield Finding("", f"{len(small)} silkscreen text(s) below {hmin} mm height or {tmin} mm stroke: {ex}",
                      refs=sorted({t.owner for t in small if t.owner}))


@check("FP-001", "core", "recommended", needs=("sch",))
def to92_narrow(p):
    """TO-92 inline at 1.27 mm: joints almost touch when soldering by hand."""
    bad = [c.ref for c in p.netlist.components.values()
           if "TO-92" in c.footprint and "Inline" in c.footprint and "Wide" not in c.footprint]
    if bad:
        yield Finding("", f"{len(bad)} TO-92 part(s) on the narrow 1.27 mm inline footprint (use TO-92_Inline_Wide "
                          f"for hand soldering): {short(bad)}", refs=bad)


@check("PCB-019", "core", "recommended")
def test_points(p):
    """Test points on GND and on every supply rail."""
    n = p.netlist
    tp_nets = {net.name for c in n.components.values() if is_testpoint(c) for net in n.nets_of(c.ref)}
    rails = [net for net in n.nets.values() if (n.is_rail(net) or n.is_ground(net)) and len(net.refs) > 2]
    miss = [x.name for x in rails if x.name not in tp_nets]
    if miss and rails:
        yield Finding("", f"no test point on {len(miss)} supply/ground net(s): {short(miss)}", nets=miss)


@check("PCB-008", "core", "recommended", needs=("sch", "pcb"))
def thin_power_tracks(p):
    """Supply-rail tracks narrower than the power minimum (necks shorter than 3 mm between pins are allowed)."""
    import math
    wmin = float(p.config.param("power_min_width_mm", 0.8))
    neck = float(p.config.param("neck_max_mm", 3.0))
    n = p.netlist
    rails = {net.name for net in n.nets.values() if n.is_rail(net)}
    by_net = defaultdict(float)
    for s in p.board.segments:
        if s.net in rails and s.width < wmin - 1e-6:
            L = math.hypot(s.x1 - s.x0, s.y1 - s.y0)
            if L > neck:
                by_net[s.net] += L
    for net, L in sorted(by_net.items(), key=lambda kv: -kv[1]):
        yield Finding("", f"net '{net}': {L:.0f} mm of track narrower than {wmin} mm", nets=[net])


@check("PCB-005", "core", "preference", needs=("pcb",))
def signal_track_width(p):
    """Signal tracks at 0.5 mm or more (0.3 only as a short neck)."""
    import math
    wmin = float(p.config.param("signal_min_width_mm", 0.5))
    neck = float(p.config.param("neck_max_mm", 3.0))
    total = defaultdict(float)
    for s in p.board.segments:
        L = math.hypot(s.x1 - s.x0, s.y1 - s.y0)
        if s.width < wmin - 1e-6 and L > neck:
            total[s.net] += L
    if total:
        top = sorted(total.items(), key=lambda kv: -kv[1])
        yield Finding("", f"{len(top)} net(s) with long tracks under {wmin} mm, e.g. "
                          + short([f"{k} {v:.0f} mm" for k, v in top], 5), nets=[k for k, _ in top])


@check("PCB-009", "core", "recommended", needs=("pcb",))
def vias_per_signal_net(p):
    """Signal nets with more than one via."""
    lim = int(p.config.param("max_vias_per_signal", 2))
    count = defaultdict(int)
    for v in p.board.vias:
        count[v.net] += 1
    gnd = re.compile(r"GND|0V|EARTH|CHASSIS|SHLD|SHIELD", re.I)
    many = sorted(((k, c) for k, c in count.items() if c > lim and k and not gnd.search(k)), key=lambda kv: -kv[1])
    if many:
        yield Finding("", f"{len(many)} net(s) with more than {lim} vias: " + short([f"{k} ({c})" for k, c in many], 6),
                      nets=[k for k, _ in many])


@check("PCB-011", "core", "recommended", needs=("pcb",))
def ground_plane(p):
    """A ground pour on at least one copper layer."""
    gnd = re.compile(r"GND|0V|EARTH", re.I)
    if not any(gnd.search(net or "") for net, _ in p.board.zones):
        yield Finding("", "no ground zone on any layer: on two-layer boards, make one side (almost) all ground")
