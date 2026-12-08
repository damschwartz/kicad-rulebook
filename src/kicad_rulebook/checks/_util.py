"""Helpers shared by the checks: part classification and value parsing."""
from __future__ import annotations

import re
from typing import Optional

from ..netlist import Component, Net, Netlist, rail_voltage

_SI = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9, "": 1.0}


def si_value(text: str, unit: str) -> Optional[float]:
    """'100n' -> 1e-7 (unit F), '4u7' -> 4.7e-6, '2n2' -> 2.2e-9, '10uF 25V' -> 1e-5."""
    t = text.replace(",", ".").replace("μ", "u").replace("µ", "u")
    m = re.search(r"(\d+(?:\.\d+)?)\s*([pnumkKMG]?)(\d*)\s*" + unit + r"?(?![A-Za-z])", t)
    if not m:
        m = re.search(r"(\d+)([pnumkKMG])(\d+)", t)
        if not m:
            return None
    num, mult, frac = m.group(1), m.group(2), m.group(3)
    if frac and "." not in num:
        num = f"{num}.{frac}"
    return float(num) * _SI.get(mult, 1.0)


def rated_voltage(c: Component) -> Optional[float]:
    for s in (c.field("Voltage", "Rating", "Voltage Rating", "V"), c.value, c.description):
        if not s:
            continue
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*V(?:DC|dc|AC|ac)?\b", s)
        if m:
            return float(m.group(1).replace(",", "."))
    return None


def is_cap(c: Component) -> bool:
    return c.prefix in ("C", "CP")


def is_polarized_cap(c: Component) -> bool:
    return c.prefix in ("C", "CP") and (c.part.startswith(("CP", "C_Polarized")) or c.footprint.split(":")[-1].startswith("CP_")
                                        or c.footprint.startswith("Capacitor_Tantalum"))


def is_resistor(c: Component) -> bool:
    return c.prefix in ("R", "RN") and not c.part.startswith(("R_Pack", "R_Network"))


def is_diode(c: Component) -> bool:
    return c.prefix in ("D", "LED")


def is_connector(c: Component) -> bool:
    return c.prefix in ("J", "P", "CN", "CON") or (c.lib.startswith("Connector") and not is_testpoint(c))


def is_ic(c: Component) -> bool:
    return c.prefix in ("U", "IC")


def is_crystal(c: Component) -> bool:
    return c.prefix in ("Y", "XTAL") or (c.prefix in ("X", "Q") and ("crystal" in c.part.lower() or "resonator" in c.part.lower()))


def is_relay(c: Component) -> bool:
    return c.prefix in ("K", "RL", "RLY") or c.lib.startswith("Relay")


def is_testpoint(c: Component) -> bool:
    return c.prefix == "TP" or "TestPoint" in c.part or "TestPoint" in c.footprint


def is_nettie(c: Component) -> bool:
    return "NetTie" in c.part or "NetTie" in c.footprint or c.prefix in ("NT",)


def signed_rail(net: Optional[Net]) -> Optional[float]:
    """Signed voltage of a net from its name: ground -> 0, '+15V' -> 15, '-15V' -> -15, unknown -> None."""
    if net is None:
        return None
    if Netlist.is_ground(net):
        return 0.0
    v = rail_voltage(net.name)
    if v is None:
        return None
    return -v if net.leaf.startswith("-") or net.leaf.upper().startswith("VEE") else v


def short(names, n: int = 8) -> str:
    names = list(names)
    return ", ".join(names[:n]) + (f" … (+{len(names) - n})" if len(names) > n else "")
