"""KiCad XML netlist (``kicad-cli sch export netlist --format kicadxml``) as plain Python objects."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class Node:
    ref: str
    pin: str
    pinfunction: str = ""
    pintype: str = ""


@dataclass
class Net:
    name: str
    code: str = ""
    netclass: str = ""
    nodes: List[Node] = field(default_factory=list)

    @property
    def leaf(self) -> str:
        """Name without the hierarchical sheet path (``/Sheet/FOO`` -> ``FOO``)."""
        return self.name.rsplit("/", 1)[-1]

    @property
    def unnamed(self) -> bool:
        return self.name.startswith(("Net-(", "unconnected-("))

    @property
    def refs(self) -> set:
        return {n.ref for n in self.nodes}


@dataclass
class Component:
    ref: str
    value: str = ""
    footprint: str = ""
    lib: str = ""
    part: str = ""
    description: str = ""
    datasheet: str = ""
    sheet: str = "/"
    fields: Dict[str, str] = field(default_factory=dict)
    dnp: bool = False
    exclude_from_bom: bool = False
    exclude_from_board: bool = False

    @property
    def prefix(self) -> str:
        m = re.match(r"[A-Za-z_#]+", self.ref)
        return m.group(0) if m else ""

    @property
    def number(self) -> Optional[int]:
        m = re.search(r"(\d+)$", self.ref)
        return int(m.group(1)) if m else None

    @property
    def libid(self) -> str:
        return f"{self.lib}:{self.part}" if self.lib else self.part

    def field(self, *names: str, default: str = "") -> str:
        low = {k.lower(): v for k, v in self.fields.items()}
        for n in names:
            v = low.get(n.lower())
            if v:
                return v
        return default


GROUND = re.compile(r"^(/.*/)?(GND\w*|AGND|DGND|PGND|SGND|0V\w*|VSS\w*|GNDA|GNDD|GNDREF|EARTH|CHASSIS\w*|Earth)$", re.I)
RAIL = re.compile(r"^(/.*/)?([+-]?\d+(?:[.,]\d+)?V\d*\w*|V\+|V-|VCC\w*|VDD\w*|VEE\w*|VBAT\w*|VIN\w*|B\+\w*|HT\w*|[+-]\w+)$", re.I)


def rail_voltage(name: str) -> Optional[float]:
    """+15V -> 15, -15V -> 15, +3V3 -> 3.3, 5V0 -> 5. None if the name carries no voltage."""
    leaf = name.rsplit("/", 1)[-1]
    m = re.match(r"^[+-]?(\d+)(?:[.,](\d+))?V(\d+)?", leaf, re.I)
    if not m:
        return None
    whole, dec, dec2 = m.group(1), m.group(2), m.group(3)
    return float(f"{whole}.{dec or dec2 or 0}")


class Netlist:
    def __init__(self, components: Dict[str, Component], nets: Dict[str, Net], sheets: List[str], tool: str = ""):
        self.components = components
        self.nets = nets
        self.sheets = sheets
        self.tool = tool
        self._pin_net: Dict[tuple, Net] = {}
        self._ref_nets: Dict[str, List[Net]] = {}
        for net in nets.values():
            for n in net.nodes:
                self._pin_net[(n.ref, n.pin)] = net
                self._ref_nets.setdefault(n.ref, []).append(net)

    # -- queries -----------------------------------------------------------------------------------------------
    def net_of(self, ref: str, pin: str) -> Optional[Net]:
        return self._pin_net.get((ref, pin))

    def nets_of(self, ref: str) -> List[Net]:
        return self._ref_nets.get(ref, [])

    def pins_of(self, ref: str) -> Dict[str, Net]:
        return {pin: net for (r, pin), net in self._pin_net.items() if r == ref}

    def nodes_of(self, ref: str) -> List[Node]:
        return [n for net in self.nets_of(ref) for n in net.nodes if n.ref == ref]

    @staticmethod
    def is_ground(net: Optional[Net]) -> bool:
        return bool(net) and bool(GROUND.match(net.name))

    @staticmethod
    def is_rail(net: Optional[Net]) -> bool:
        return bool(net) and not Netlist.is_ground(net) and (net.netclass.lower() in ("power", "pwr") or bool(RAIL.match(net.name)))

    def by_prefix(self, *prefixes: str) -> List[Component]:
        return [c for c in self.components.values() if c.prefix in prefixes]

    def two_terminal(self, comp: Component):
        pins = self.pins_of(comp.ref)
        return list(pins.values()) if len(pins) == 2 else None


def load(path: str) -> Netlist:
    root = ET.parse(path).getroot()
    tool = root.findtext("design/tool", "")
    sheets = [s.get("name", "/") for s in root.findall("design/sheet")]
    comps: Dict[str, Component] = {}
    for c in root.findall("components/comp"):
        ref = c.get("ref")
        fields = {f.get("name"): (f.text or "") for f in c.findall("fields/field")}
        props = {p.get("name"): p.get("value", "") for p in c.findall("property")}
        ls = c.find("libsource")
        comps[ref] = Component(
            ref=ref,
            value=c.findtext("value", ""),
            footprint=c.findtext("footprint", ""),
            lib=ls.get("lib", "") if ls is not None else "",
            part=ls.get("part", "") if ls is not None else "",
            description=c.findtext("description", "") or (ls.get("description", "") if ls is not None else ""),
            datasheet=c.findtext("datasheet", ""),
            sheet=(c.find("sheetpath").get("names", "/") if c.find("sheetpath") is not None else "/"),
            fields=fields,
            dnp="dnp" in props,
            exclude_from_bom="exclude_from_bom" in props,
            exclude_from_board="exclude_from_board" in props,
        )
    nets: Dict[str, Net] = {}
    for n in root.findall("nets/net"):
        net = Net(name=n.get("name"), code=n.get("code", ""), netclass=n.get("class", ""))
        for nd in n.findall("node"):
            net.nodes.append(Node(nd.get("ref"), nd.get("pin"), nd.get("pinfunction", ""), nd.get("pintype", "")))
        nets[net.name] = net
    return Netlist(comps, nets, sheets, tool)
