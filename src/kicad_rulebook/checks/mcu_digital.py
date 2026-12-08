"""mcu-digital: microcontrollers, logic and control I/O."""
from __future__ import annotations

import re

from . import Finding, check
from ._util import is_cap, is_connector, is_crystal, is_diode, is_relay, is_resistor, short, signed_rail
from ..pcb import bbox_gap, dist, seg_point_dist
from ..project import MCU_PATTERN

MODULE = re.compile(r"NUCLEO|Arduino|Pico|DevKit|Teensy|Module", re.I)
PROG = re.compile(r"ISP|SWD|JTAG|UPDI|PDI|Tag.?Connect|Cortex|ICSP|Debug|Prog", re.I)
PROG_PIN = re.compile(r"RESET|NRST|SWDIO|SWCLK|TMS|TCK|TDI|TDO|MOSI|MISO|SCK|UPDI|PDI|PGEC|PGED|MCLR", re.I)
RESET_PIN = re.compile(r"^~?\{?N?RE?SE?T\}?$|NRST|RESET|MCLR|RST", re.I)


def mcus(n):
    return [c for c in n.components.values() if (MCU_PATTERN.search(f"{c.value} {c.part}") or c.lib.startswith("MCU_"))
            and not MODULE.search(f"{c.value} {c.part}")]


def _to(n, net, pred):
    return [n.components[nd.ref] for nd in net.nodes if nd.ref in n.components and pred(n.components[nd.ref])]


def _other_net(n, c, net):
    for x in n.pins_of(c.ref).values():
        if x is not net:
            return x
    return None


@check("MCU-003", "mcu-digital", "recommended")
def programming_access(p):
    """Each MCU reachable by a programming/debug header."""
    n = p.netlist
    for m in mcus(n):
        prog_nets = {n.net_of(m.ref, nd.pin).name for nd in n.nodes_of(m.ref)
                     if PROG_PIN.search(nd.pinfunction or "") and n.net_of(m.ref, nd.pin)}
        ok = False
        for c in n.components.values():
            if not is_connector(c):
                continue
            shared = {x.name for x in n.nets_of(c.ref)} & prog_nets
            if PROG.search(f"{c.value} {c.part}") or len(shared) >= 3:
                ok = True
                break
        if not ok:
            yield Finding("", f"{m.ref} ({m.value}): no programming/debug header found (ISP/SWD/JTAG/UPDI)", refs=[m.ref])


@check("MCU-016", "mcu-digital", "required")
def reset_pin(p):
    """Reset pin pulled up (or with its internal pull-up documented) and not floating."""
    n = p.netlist
    for m in mcus(n):
        for nd in n.nodes_of(m.ref):
            if not RESET_PIN.search(nd.pinfunction or ""):
                continue
            net = n.net_of(m.ref, nd.pin)
            if net is None:
                continue
            if net.name.startswith("unconnected"):
                yield Finding("", f"{m.ref} reset pin {nd.pin} is not connected", refs=[m.ref])
                continue
            pull = [r for r in _to(n, net, is_resistor) if n.is_rail(_other_net(n, r, net))]
            cap = [c for c in _to(n, net, is_cap) if n.is_ground(_other_net(n, c, net))]
            if not pull and not cap and not n.is_rail(net):
                yield Finding("", f"{m.ref} reset ({net.name}): no pull-up resistor nor capacitor to ground", refs=[m.ref],
                              nets=[net.name], severity="warning")


@check("MCU-001", "mcu-digital", "required")
def crystal_load_caps(p):
    """Each crystal pin has its load capacitor to ground."""
    n = p.netlist
    for y in n.components.values():
        if not is_crystal(y):
            continue
        pins = n.pins_of(y.ref)
        sig = [x for x in pins.values() if not n.is_ground(x)]
        if len(pins) >= 3 and len(sig) == 2 and "resonator" in f"{y.part} {y.value}".lower():
            continue  # resonator with built-in caps
        for net in sig:
            caps = [c for c in _to(n, net, is_cap) if n.is_ground(_other_net(n, c, net))]
            if not caps and not net.name.startswith("unconnected"):
                yield Finding("", f"{y.ref} ({y.value}): no load capacitor from {net.name} to ground", refs=[y.ref],
                              nets=[net.name])


@check("MCU-001", "mcu-digital", "required", needs=("sch", "pcb"))
def crystal_placement(p):
    """Crystal next to the MCU and nothing of other nets routed under it."""
    n, b = p.netlist, p.board
    lim = float(p.config.param("crystal_max_mm", 10.0))
    ms = [b.get(m.ref) for m in mcus(n) if b.get(m.ref)]
    for y in n.components.values():
        if not is_crystal(y) or not b.get(y.ref):
            continue
        yf = b.get(y.ref)
        yn = {pd.net for pd in yf.pads}
        near = [(min(dist((pd.x, pd.y), (q.x, q.y)) for pd in mf.pads for q in yf.pads if pd.net in yn and pd.net), mf.ref)
                for mf in ms if any(pd.net in yn and pd.net for pd in mf.pads)]
        if near:
            d, mref = min(near)
            if d > lim:
                yield Finding("", f"{y.ref} is {d:.1f} mm from {mref}'s clock pins (limit {lim:g} mm)", refs=[y.ref, mref],
                              where=(yf.x, yf.y), severity="warning")
        x0, y0, x1, y1 = yf.body()
        under = sorted({s.net for s in b.segments if s.net not in yn and s.net and (
            x0 <= s.x0 <= x1 and y0 <= s.y0 <= y1 or x0 <= s.x1 <= x1 and y0 <= s.y1 <= y1 or
            seg_point_dist((x0 + x1) / 2, (y0 + y1) / 2, s.x0, s.y0, s.x1, s.y1) < min(x1 - x0, y1 - y0) / 2)
            and not n.is_ground(n.nets.get(s.net))})
        if under:
            yield Finding("", f"{y.ref}: tracks of other nets under the crystal ({short(under, 4)}): keep the area clear",
                          refs=[y.ref], nets=under, where=(yf.x, yf.y), severity="warning")


@check("MCU-018", "mcu-digital", "required")
def i2c_pullups(p):
    """I²C lines have pull-ups."""
    n = p.netlist
    for net in n.nets.values():
        if not re.search(r"(^|[_/])(I2C\d?_)?(SDA|SCL)\d?($|_)", net.leaf, re.I) or len(net.nodes) < 2:
            continue
        pull = [r for r in _to(n, net, is_resistor) if n.is_rail(_other_net(n, r, net))]
        if not pull:
            yield Finding("", f"I²C net '{net.name}' has no pull-up resistor (unless a module on the bus has one)",
                          nets=[net.name])


@check("MCU-006", "mcu-digital", "required")
def floating_inputs(p):
    """Logic inputs left unconnected (CMOS inputs must go to a rail; BOOT pins must be defined)."""
    n = p.netlist
    out = {}
    for net in n.nets.values():
        if not net.name.startswith("unconnected") or len(net.nodes) != 1:
            continue
        nd = net.nodes[0]
        c = n.components.get(nd.ref)
        if c is None or c.prefix not in ("U", "IC"):
            continue
        if nd.pintype == "input" or re.search(r"BOOT", nd.pinfunction or "", re.I):
            out.setdefault(c.ref, []).append(f"{nd.pin}{'/' + nd.pinfunction if nd.pinfunction else ''}")
    for ref, pins in sorted(out.items()):
        yield Finding("", f"{ref} ({n.components[ref].value}): input pin(s) left floating: {', '.join(pins)}", refs=[ref])


@check("MCU-013", "mcu-digital", "required")
def relay_flyback(p):
    """Relay coils (and other inductive loads) have a flyback diode with the cathode to the positive side."""
    n = p.netlist
    for k in n.components.values():
        if not is_relay(k):
            continue
        knets = {x.name for x in n.nets_of(k.ref)}
        diodes = [d for d in n.components.values() if is_diode(d) and len({x.name for x in n.nets_of(d.ref)} & knets) == 2]
        if not diodes:
            yield Finding("", f"{k.ref} ({k.value}): no diode across the coil", refs=[k.ref])
            continue
        for d in diodes:
            nodes = n.nodes_of(d.ref)
            kpin = next((x.pin for x in nodes if (x.pinfunction or "").upper().startswith("K")), "1")
            apin = next((x.pin for x in nodes if x.pin != kpin), "2")
            vk, va = signed_rail(n.net_of(d.ref, kpin)), signed_rail(n.net_of(d.ref, apin))
            if vk is not None and va is None and vk <= 0 or va is not None and vk is None and va > 0 or \
                    vk is not None and va is not None and vk < va:
                yield Finding("", f"{d.ref} across {k.ref}: the cathode should go to the positive side of the coil",
                              refs=[d.ref, k.ref])


@check("MCU-020", "mcu-digital", "recommended")
def io_to_connector(p):
    """MCU pins wired straight to an off-board connector, with no series resistor or ESD part."""
    n = p.netlist
    for m in mcus(n):
        for nd in n.nodes_of(m.ref):
            net = n.net_of(m.ref, nd.pin)
            if net is None or n.is_rail(net) or n.is_ground(net) or PROG_PIN.search(nd.pinfunction or ""):
                continue
            others = [n.components[x.ref] for x in net.nodes if x.ref != m.ref and x.ref in n.components]
            if others and all(is_connector(c) for c in others) and not any(PROG.search(f"{c.value} {c.part}") for c in others):
                yield Finding("", f"{m.ref} pin {nd.pin} ({net.name}) goes straight to {others[0].ref}: add a series "
                                  "resistor and/or ESD protection", refs=[m.ref, others[0].ref], nets=[net.name])
