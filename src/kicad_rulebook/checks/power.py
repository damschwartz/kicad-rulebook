"""power: decoupling, polarity and voltage ratings."""
from __future__ import annotations

from . import Finding, check
from ._util import is_cap, is_ic, is_polarized_cap, rated_voltage, short, signed_rail
from ..pcb import dist


def _decoupling_caps(n, net):
    """Capacitors with one pin on ``net`` and the other on ground or another rail."""
    out = []
    for nd in net.nodes:
        c = n.components.get(nd.ref)
        if c is None or not is_cap(c):
            continue
        pins = n.pins_of(c.ref)
        if len(pins) != 2:
            continue
        other = [x for x in pins.values() if x is not net]
        if other and (n.is_ground(other[0]) or n.is_rail(other[0])):
            out.append(c.ref)
    return out


def _ic_supply_pins(n):
    for c in n.components.values():
        if not is_ic(c):
            continue
        for nd in n.nodes_of(c.ref):
            if nd.pintype != "power_in":
                continue
            net = n.net_of(c.ref, nd.pin)
            if net is None or n.is_ground(net) or net.unnamed and len(net.nodes) == 1:
                continue
            yield c, nd, net


@check("PWR-001", "power", "required")
def ic_without_decoupling(p):
    """Every IC supply pin has a capacitor from its net to ground (by netlist topology)."""
    n = p.netlist
    missing = {}
    for c, nd, net in _ic_supply_pins(n):
        if not _decoupling_caps(n, net):
            missing.setdefault(c.ref, []).append(f"pin {nd.pin} ({net.name})")
    for ref, pins in sorted(missing.items()):
        yield Finding("", f"{ref} ({n.components[ref].value}): no decoupling capacitor on {', '.join(pins)}", refs=[ref])


@check("PWR-001", "power", "required", needs=("sch", "pcb"))
def decoupling_distance(p):
    """The nearest decoupling capacitor sits close to each IC supply pin on the PCB."""
    n, b = p.netlist, p.board
    lim = float(p.config.param("decoupling_max_mm", 6.0))
    for c, nd, net in _ic_supply_pins(n):
        fp = b.get(c.ref)
        pad = fp.pad(nd.pin) if fp else None
        caps = _decoupling_caps(n, net)
        if pad is None or not caps:
            continue
        best, which = 1e9, ""
        for ref in caps:
            cf = b.get(ref)
            if cf is None:
                continue
            for cp in cf.pads:
                if cp.net == pad.net:
                    d = dist((pad.x, pad.y), (cp.x, cp.y))
                    if d < best:
                        best, which = d, ref
        if which and best > lim:
            yield Finding("", f"{c.ref} pin {nd.pin} ({net.name}): nearest decoupling cap {which} is {best:.1f} mm away "
                              f"(limit {lim:g} mm)", refs=[c.ref, which], where=(pad.x, pad.y), severity="warning")


@check("PWR-005", "power", "required")
def electrolytic_polarity(p):
    """Polarised capacitors with the + pin on the more negative net."""
    n = p.netlist
    for c in n.components.values():
        if not is_polarized_cap(c):
            continue
        pos, neg = n.net_of(c.ref, "1"), n.net_of(c.ref, "2")
        vp, vn = signed_rail(pos), signed_rail(neg)
        if vp is not None and vn is not None and vp < vn:
            yield Finding("", f"{c.ref} ({c.value}): + on {pos.name} ({vp:+g} V) but − on {neg.name} ({vn:+g} V): reversed",
                          refs=[c.ref], nets=[pos.name, neg.name])


@check("PWR-006", "power", "required")
def voltage_rating(p):
    """Parts whose rated voltage (from value or a Voltage field) is below the voltage across them."""
    n = p.netlist
    margin = float(p.config.param("voltage_margin", 1.0))
    for c in n.components.values():
        if c.prefix not in ("C", "CP", "F", "D"):
            continue
        rated = rated_voltage(c)
        if rated is None:
            continue
        nets = list(n.pins_of(c.ref).values())
        vs = [signed_rail(x) for x in nets]
        known = [v for v in vs if v is not None]
        if c.prefix == "F":
            across = max((abs(v) for v in known), default=None)
        elif len(known) == 2:
            across = abs(known[0] - known[1])
        else:
            continue
        if c.prefix == "D":
            continue  # diodes: Zener voltage is not a rating
        if across and rated < across * margin:
            yield Finding("", f"{c.ref} ({c.value}) rated {rated:g} V sits across {across:g} V", refs=[c.ref],
                          nets=[x.name for x in nets])


@check("PWR-004", "power", "recommended")
def board_entry_bulk(p):
    """Bulk capacitance per rail at the board's power input."""
    n = p.netlist
    lim = float(p.config.param("bulk_min_uF", 10.0)) * 1e-6
    from ._util import si_value
    for net in n.nets.values():
        if not n.is_rail(net) or len(net.nodes) < 3:
            continue
        if not any(n.components.get(nd.ref) and n.components[nd.ref].lib.startswith("Connector") or nd.ref[:1] == "J"
                   for nd in net.nodes):
            continue
        caps = [n.components[r] for r in _decoupling_caps(n, net)]
        if not any((si_value(c.value, "F") or 0) >= lim for c in caps):
            yield Finding("", f"rail '{net.name}' enters through a connector but has no capacitor ≥ {lim * 1e6:g} µF",
                          nets=[net.name])
