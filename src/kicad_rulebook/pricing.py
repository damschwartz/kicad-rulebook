"""Price and stock for a BOM, with the checks of rule FAB-004 (status, stock, MOQ, pitch vs footprint)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional

from . import suppliers as sup
from .bom import Line


@dataclass
class Priced:
    line: Line
    qty: int
    info: Optional[sup.PartInfo] = None
    flags: List[str] = field(default_factory=list)

    @property
    def unit(self) -> Optional[float]:
        return self.info.unit_price(self.qty) if self.info else None

    @property
    def total(self) -> Optional[float]:
        u = self.unit
        return u * self.qty if u is not None else None


def _pitch_mm(text: str) -> Optional[float]:
    m = re.search(r"P(\d+(?:\.\d+)?)mm", text) or re.search(r"(\d+(?:\.\d+)?)\s*mm", text)
    return float(m.group(1)) if m else None


def price(lines: List[Line], boards: int = 1, names: Optional[List[str]] = None) -> List[Priced]:
    clients = sup.enabled(names)
    if not clients:
        raise RuntimeError("no supplier credentials found: set DIGIKEY_CLIENT_ID/DIGIKEY_CLIENT_SECRET or MOUSER_API_KEY "
                           "(see docs/purchasing-apis.md)")
    out = []
    for l in lines:
        q = l.qty * boards
        pr = Priced(l, q)
        for c in clients:
            pn = l.suppliers.get(c.name) or l.mpn
            if not pn:
                continue
            try:
                info = c.lookup(pn)
            except Exception as e:  # network or API errors: keep going, report on the line
                pr.flags.append(f"{c.name}: {e}")
                continue
            if info:
                pr.info = info
                break
        if not (l.mpn or l.suppliers):
            pr.flags.append("no part number")
        elif pr.info is None:
            pr.flags.append("not found")
        else:
            i = pr.info
            if i.risky_status:
                pr.flags.append(f"status: {i.status}")
            if i.stock is not None and i.stock < q:
                pr.flags.append(f"stock {i.stock} < {q}")
            if i.moq and i.moq > q:
                pr.flags.append(f"MOQ {i.moq} > {q}")
            fp_pitch = _pitch_mm(l.footprint)
            for k, v in (i.params or {}).items():
                if k and "pitch" in k.lower() or k and "spacing" in k.lower():
                    pp = _pitch_mm(v or "")
                    if fp_pitch and pp and abs(pp - fp_pitch) > 0.05:
                        pr.flags.append(f"{k} {v} ≠ footprint {fp_pitch:g} mm")
        out.append(pr)
    return out


def as_text(rows: List[Priced]) -> str:
    cur = next((r.info.currency for r in rows if r.info and r.info.currency), "")
    out = [f"{'Qty':>5}  {'Refs':<22} {'Part':<26} {'Supplier':<9} {'Stock':>8} {'Unit':>8} {'Total':>9}  Flags"]
    total = 0.0
    for r in rows:
        i = r.info
        t = r.total
        total += t or 0
        out.append(f"{r.qty:>5}  {r.line.refs_text[:22]:<22} {(r.line.mpn or r.line.value)[:26]:<26} "
                   f"{(i.supplier if i else '-'):<9} {(str(i.stock) if i and i.stock is not None else '-'):>8} "
                   f"{(f'{r.unit:.4f}' if r.unit is not None else '-'):>8} {(f'{t:.2f}' if t is not None else '-'):>9}  "
                   + "; ".join(r.flags))
    out.append(f"\nTotal (lines with a price): {total:.2f} {cur}. Flagged lines: {sum(1 for r in rows if r.flags)}")
    return "\n".join(out)
