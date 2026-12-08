"""JLCPCB package: Gerbers + drill (zipped), and for PCBA the BOM and CPL in JLC's column format.

Only SMD parts go to PCBA by default; through-hole parts are listed for hand soldering. Rotations from KiCad do not
always match JLC's library (rule FAB-003): known offsets are applied and the result must still be checked in JLC's
preview before paying.
"""
from __future__ import annotations

import csv
import os
import re
import tempfile
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple

from .. import kicad
from ..bom import Line, build, natural

LAYERS_2 = "F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"

# Footprint name regex -> degrees to add for JLC. Starting point only: confirm each in JLC's 3D preview.
ROTATION_OFFSETS: List[Tuple[str, float]] = [
    (r"^SOT-23", 180), (r"^SOT-223", 180), (r"^SOT-89", 180), (r"^TO-252", 180), (r"^SOIC-", 270), (r"^TSSOP-", 270),
    (r"^MSOP-", 270), (r"^SOP-", 270), (r"^QFN-", 270), (r"^LQFP-", 270), (r"^CP_Elec_", 180), (r"^D_SOD-123", 180),
    (r"^SOD-123", 180),
]


def gerbers_zip(pcb: Path, out_zip: Path, layers: str = LAYERS_2) -> Path:
    with tempfile.TemporaryDirectory(prefix="krb_gerber_") as d:
        kicad.gerbers(pcb, d, layers)
        with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(os.listdir(d)):
                z.write(os.path.join(d, f), f)
    return out_zip


def _rot(fp_name: str, rot: float, extra: Dict[str, float]) -> float:
    for pat, off in list(extra.items()) + ROTATION_OFFSETS:
        if re.search(pat, fp_name):
            return (rot + float(off)) % 360
    return rot % 360


def pcba(lines: List[Line], pos_csv: Path, outdir: Path, name: str, hand: List[str] = (), all_parts: bool = False,
         offsets: Dict[str, float] | None = None) -> dict:
    hand = set(hand)
    bom_rows = [["Comment", "Designator", "Footprint", "LCSC Part #"]]
    by_ref, hand_lines = {}, []
    for l in lines:
        refs = [r for r in l.refs if r not in hand]
        if not refs or (not l.smd and not all_parts):
            hand_lines.append(l)
            continue
        comment = l.mpn or l.value
        bom_rows.append([comment, ",".join(sorted(refs, key=natural)), l.footprint.split(":")[-1], l.suppliers.get("lcsc", "")])
        for r in refs:
            by_ref[r] = l
    cpl_rows = [["Designator", "Mid X", "Mid Y", "Layer", "Rotation"]]
    with open(pos_csv, encoding="utf-8") as f:
        for p in csv.DictReader(f):
            ref = p.get("Ref")
            if ref not in by_ref:
                continue
            fp_name = by_ref[ref].footprint.split(":")[-1]
            cpl_rows.append([ref, f"{float(p['PosX']):.3f}mm", f"{float(p['PosY']):.3f}mm",
                             "Top" if p.get("Side", "top") == "top" else "Bottom",
                             f"{_rot(fp_name, float(p['Rot']), offsets or {}):.0f}"])
    bom_path, cpl_path = outdir / f"{name}_BOM_JLC.csv", outdir / f"{name}_CPL_JLC.csv"
    for path, rows in ((bom_path, bom_rows), (cpl_path, cpl_rows)):
        with open(path, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows(rows)
    no_lcsc = [r[1] for r in bom_rows[1:] if not r[3]]
    return {"bom": bom_path, "cpl": cpl_path, "pcba_lines": len(bom_rows) - 1, "placements": len(cpl_rows) - 1,
            "hand": [f"{l.refs_text} {l.value}" for l in hand_lines], "without_lcsc": no_lcsc}


def package(project, outdir: Path, with_pcba: bool = True, hand: List[str] = (), all_parts: bool = False) -> dict:
    outdir.mkdir(parents=True, exist_ok=True)
    res = {"gerbers": gerbers_zip(project.pcb, outdir / f"{project.name}_gerbers.zip")}
    if with_pcba and project.has_sch:
        pos = outdir / f"{project.name}_pos.csv"
        kicad.positions(project.pcb, str(pos))
        offs = project.config.bom.get("jlc_rotation", {}) if project.config.bom else {}
        res.update(pcba(build(project.netlist), pos, outdir, project.name, hand, all_parts, offs))
    return res
