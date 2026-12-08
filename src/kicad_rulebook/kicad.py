"""Thin wrapper around kicad-cli (KiCad 8+; tested with 10.0)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CANDIDATES = {
    "darwin": ["/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"],
    "win32": [r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe", r"C:\Program Files\KiCad\9.0\bin\kicad-cli.exe",
              r"C:\Program Files\KiCad\8.0\bin\kicad-cli.exe"],
    "linux": ["/usr/bin/kicad-cli", "/usr/local/bin/kicad-cli"],
}


class KicadCliError(RuntimeError):
    pass


def find_cli() -> str:
    env = os.environ.get("KICAD_CLI")
    if env:
        return env
    found = shutil.which("kicad-cli")
    if found:
        return found
    for c in CANDIDATES.get(sys.platform, []):
        if Path(c).exists():
            return c
    raise KicadCliError("kicad-cli not found: install KiCad or set KICAD_CLI to its path")


def run(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    cmd = [find_cli(), *args]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if check and p.returncode not in (0, 5):  # 5 = violations found (ERC/DRC with --exit-code-violations)
        raise KicadCliError(f"{' '.join(args[:3])} failed ({p.returncode}): {p.stderr.strip() or p.stdout.strip()}")
    return p


def version() -> str:
    return run("version").stdout.strip()


def _tmp(suffix: str) -> str:
    fd, path = tempfile.mkstemp(suffix=suffix, prefix="krb_")
    os.close(fd)
    return path


def erc(sch: Path) -> dict:
    out = _tmp(".json")
    try:
        run("sch", "erc", "--format", "json", "--severity-all", "-o", out, str(sch))
        with open(out, encoding="utf-8") as f:
            return json.load(f)
    finally:
        os.unlink(out)


def drc(pcb: Path, schematic_parity: bool = True) -> dict:
    out = _tmp(".json")
    args = ["pcb", "drc", "--format", "json", "--severity-all", "-o", out]
    if schematic_parity:
        args.append("--schematic-parity")
    try:
        run(*args, str(pcb))
        with open(out, encoding="utf-8") as f:
            return json.load(f)
    finally:
        os.unlink(out)


def netlist_xml(sch: Path, out: str | None = None) -> str:
    """Export the KiCad XML netlist; returns its path (a temp file unless ``out`` is given)."""
    out = out or _tmp(".xml")
    run("sch", "export", "netlist", "--format", "kicadxml", "-o", out, str(sch))
    return out


def positions(pcb: Path, out: str, side: str = "both", smd_only: bool = False) -> str:
    args = ["pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", side, "-o", out]
    if smd_only:
        args.append("--smd-only")
    run(*args, str(pcb))
    return out


def gerbers(pcb: Path, outdir: str, layers: str | None = None) -> None:
    os.makedirs(outdir, exist_ok=True)
    args = ["pcb", "export", "gerbers", "--no-x2", "--subtract-soldermask", "--check-zones", "-o", outdir + os.sep]
    if layers:
        args += ["--layers", layers]
    run(*args, str(pcb))
    run("pcb", "export", "drill", "--format", "excellon", "--excellon-separate-th", "--drill-origin", "absolute",
        "--excellon-units", "mm", "--generate-map", "--map-format", "gerberx2", "-o", outdir + os.sep, str(pcb))


def sch_pdf(sch: Path, out: str) -> str:
    run("sch", "export", "pdf", "-o", out, str(sch))
    return out
