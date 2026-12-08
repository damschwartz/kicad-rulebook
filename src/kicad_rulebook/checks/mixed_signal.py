"""mixed-signal: keep clocks and logic away from analogue parts."""
from __future__ import annotations

from . import Finding, check
from ._util import is_crystal
from .analog_audio import OPAMP
from ..pcb import bbox_gap


@check("AUD-001", "mixed-signal", "required", needs=("sch", "pcb"))
def crystal_near_analog(p):
    """Crystals and oscillators kept away from op-amps."""
    n, b = p.netlist, p.board
    lim = float(p.config.param("clock_to_analog_mm", 15.0))
    clocks = [b.get(c.ref) for c in n.components.values() if (is_crystal(c) or c.prefix == "X") and b.get(c.ref)]
    amps = [b.get(c.ref) for c in n.components.values() if OPAMP.search(f"{c.value} {c.part} {c.lib}") and b.get(c.ref)]
    for y in clocks:
        for a in amps:
            g = bbox_gap(y.body(), a.body())
            if g < lim:
                yield Finding("", f"{y.ref} (clock) is {g:.1f} mm from analogue part {a.ref} (keep ≥ {lim:g} mm)",
                              refs=[y.ref, a.ref], where=(y.x, y.y), severity="warning")
