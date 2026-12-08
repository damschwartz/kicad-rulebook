"""analog-audio: dielectrics and op-amp outputs."""
from __future__ import annotations

import re

from . import Finding, check
from ._util import is_connector, short, si_value

STABLE = re.compile(r"C0G|COG|NP0|NPO|film|PP\b|PPS|PS\b|PET|MKP|MKT|mica|polyprop|polystyr|WIMA|Styroflex", re.I)
OPAMP = re.compile(r"OPA\d|NE553|TL07|TL08|LM4562|LME49|AD8\d|ADA4|LT1\d|OP2\d|OP0|5532|5534|4558|2520|990|MC33078|"
                   r"OPAMP|Amplifier_Operational", re.I)


@check("AUD-007", "analog-audio", "required")
def small_cap_dielectric(p):
    """Ceramic capacitors ≤ 10 nF in signal paths specified as C0G/NP0 (or film)."""
    n = p.netlist
    lim = float(p.config.param("c0g_max_nF", 10.0)) * 1e-9
    bad = []
    for c in n.components.values():
        if c.prefix != "C" or c.part.startswith("CP"):
            continue
        v = si_value(c.value, "F")
        if v is None or v > lim:
            continue
        nets = list(n.pins_of(c.ref).values())
        if any(n.is_rail(x) for x in nets):
            continue  # supply bypass
        text = " ".join([c.value, c.description] + list(c.fields.values()))
        if not STABLE.search(text):
            bad.append(c.ref)
    if bad:
        yield Finding("", f"{len(bad)} signal capacitor(s) ≤ {lim * 1e9:g} nF without a stated dielectric "
                          f"(C0G/NP0 or film): {short(bad)}. Add it to the value or a 'Dielectric' field",
                      refs=bad, severity="warning")


@check("AUD-008", "analog-audio", "required")
def opamp_output_to_connector(p):
    """Op-amp outputs that reach a connector with no series resistor."""
    n = p.netlist
    for c in n.components.values():
        if not OPAMP.search(f"{c.value} {c.part} {c.lib}"):
            continue
        for nd in n.nodes_of(c.ref):
            if nd.pintype != "output":
                continue
            net = n.net_of(c.ref, nd.pin)
            conns = [x.ref for x in net.nodes if x.ref in n.components and is_connector(n.components[x.ref])]
            if conns:
                yield Finding("", f"{c.ref} output pin {nd.pin} ({net.name}) reaches {conns[0]} directly: add 47–100 Ω in "
                                  "series so cable capacitance cannot make it oscillate (ignore for short board-to-board links)",
                              refs=[c.ref, conns[0]], nets=[net.name], severity="warning")
