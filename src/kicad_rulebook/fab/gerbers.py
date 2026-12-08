"""Fabrication files for any board house: Gerbers + Excellon drill in one zip, and optionally a pick-and-place file.

The files follow FAB-001 (`--no-x2 --subtract-soldermask --check-zones`, separate plated/non-plated drill, absolute
origin), which JLCPCB, PCBWay, OSH Park, Aisler, Eurocircuits and most other fabs accept. The layer list comes from
the board, so 4- and 6-layer boards get their inner copper too.
"""
from __future__ import annotations

import os
import tempfile
import zipfile
from pathlib import Path
from typing import List

from .. import kicad

TECH_LAYERS = ["F.Paste", "B.Paste", "F.SilkS", "B.SilkS", "F.Mask", "B.Mask", "Edge.Cuts"]


def layers_for(copper: List[str]) -> str:
    return ",".join(list(copper or ["F.Cu", "B.Cu"]) + TECH_LAYERS)


def gerbers_zip(pcb: Path, out_zip: Path, layers: str) -> List[str]:
    with tempfile.TemporaryDirectory(prefix="krb_gerber_") as d:
        kicad.gerbers(pcb, d, layers)
        names = sorted(os.listdir(d))
        with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
            for f in names:
                z.write(os.path.join(d, f), f)
    return names


def package(project, outdir: Path, pos: bool = False) -> dict:
    outdir.mkdir(parents=True, exist_ok=True)
    copper = project.board.copper_layers
    out_zip = outdir / f"{project.name}_gerbers.zip"
    files = gerbers_zip(project.pcb, out_zip, layers_for(copper))
    res = {"gerbers": out_zip, "copper_layers": len(copper) or 2, "files": len(files)}
    if pos:
        res["pos"] = Path(kicad.positions(project.pcb, str(outdir / f"{project.name}_pos.csv")))
    return res
