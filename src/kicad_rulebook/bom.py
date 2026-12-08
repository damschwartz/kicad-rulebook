"""Grouped BOM from the schematic netlist, and CSV formats for distributors and JLC."""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from typing import Dict, List

from .netlist import Component, Netlist

MPN_KEYS = ("MPN", "Manufacturer Part Number", "Manufacturer_Part_Number", "MFR PN", "Mfr. No", "PartNumber")
MFR_KEYS = ("Manufacturer", "MFR", "Mfr", "Manufacturer_Name")
SUPPLIER_KEYS = {
    "digikey": ("DigiKey", "Digi-Key_PN", "DigiKey Part", "DigiKey_PN", "Digikey"),
    "mouser": ("Mouser", "Mouser Part Number", "Mouser_PN", "Mouser PN"),
    "lcsc": ("LCSC", "LCSC Part", "LCSC Part #", "JLCPCB", "JLC"),
}
SKIP_PREFIX = ("H", "MH", "FID", "LOGO", "G", "TP", "NT", "#")


def natural(ref: str):
    m = re.match(r"([A-Za-z_#]*)(\d*)(.*)", ref)
    return (m.group(1), int(m.group(2) or 0), m.group(3))


@dataclass
class Line:
    value: str
    footprint: str
    mpn: str = ""
    manufacturer: str = ""
    description: str = ""
    suppliers: Dict[str, str] = field(default_factory=dict)
    refs: List[str] = field(default_factory=list)
    fields: Dict[str, str] = field(default_factory=dict)

    @property
    def qty(self) -> int:
        return len(self.refs)

    @property
    def refs_text(self) -> str:
        return " ".join(sorted(self.refs, key=natural))

    @property
    def smd(self) -> bool:
        return bool(re.search(r"_SMD:|Package_SO:|Package_DFN|Package_QFP|Package_SON|Package_TO_SOT_SMD|SOT-|SOD-|"
                              r"QFN|TSSOP|MSOP|_0402|_0603|_0805|_1206|_1210|_2512", self.footprint))


def build(n: Netlist, include_dnp: bool = False, skip_prefixes=SKIP_PREFIX) -> List[Line]:
    groups: Dict[tuple, Line] = {}
    for c in n.components.values():
        if c.exclude_from_bom or (c.dnp and not include_dnp) or c.prefix in skip_prefixes or c.ref.startswith("#"):
            continue
        line = _line(c)
        key = (line.value, line.footprint, line.mpn, line.manufacturer)
        if key not in groups:
            groups[key] = line
        groups[key].refs.append(c.ref)
    return sorted(groups.values(), key=lambda l: natural(sorted(l.refs, key=natural)[0]))


def _line(c: Component) -> Line:
    sup = {k: c.field(*keys) for k, keys in SUPPLIER_KEYS.items() if c.field(*keys)}
    extra = {k: v for k, v in c.fields.items() if k not in ("Footprint", "Datasheet", "Description", "Reference", "Value")
             and v and not k.startswith(("Sim.", "ki_"))}
    return Line(value=c.value, footprint=c.footprint, mpn=c.field(*MPN_KEYS), manufacturer=c.field(*MFR_KEYS),
                description=c.description, suppliers=sup, fields=extra)


def _csv(rows) -> str:
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue()


def to_csv(lines: List[Line], boards: int = 1) -> str:
    rows = [["Qty", "Refs", "Value", "Footprint", "Manufacturer", "MPN", "DigiKey", "Mouser", "LCSC", "Description"]]
    for l in lines:
        rows.append([l.qty * boards, l.refs_text, l.value, l.footprint.split(":")[-1], l.manufacturer, l.mpn,
                     l.suppliers.get("digikey", ""), l.suppliers.get("mouser", ""), l.suppliers.get("lcsc", ""), l.description])
    return _csv(rows)


def to_mouser(lines: List[Line], boards: int = 1, spare: Dict[str, int] | None = None) -> str:
    """Mouser BOM import: quantity FIRST (otherwise Mouser reads refs as part numbers or sets every qty to 1)."""
    rows = [["Quantity", "Mouser Part Number", "Manufacturer Part Number", "Customer Part Number"]]
    for l in lines:
        if not (l.suppliers.get("mouser") or l.mpn):
            continue
        rows.append([l.qty * boards + (spare or {}).get(l.mpn, 0), l.suppliers.get("mouser", ""), l.mpn, l.refs_text[:30]])
    return _csv(rows)


def to_digikey(lines: List[Line], boards: int = 1) -> str:
    """DigiKey BOM manager / cart upload: Quantity, Part Number, Customer Reference."""
    rows = [["Quantity", "Part Number", "Manufacturer Part Number", "Customer Reference"]]
    for l in lines:
        if not (l.suppliers.get("digikey") or l.mpn):
            continue
        rows.append([l.qty * boards, l.suppliers.get("digikey", ""), l.mpn, l.refs_text[:48]])
    return _csv(rows)


def missing_part_numbers(lines: List[Line]) -> List[Line]:
    return [l for l in lines if not l.mpn and not l.suppliers]
