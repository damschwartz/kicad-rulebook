"""The example project in examples/riaa-preamp stays consistent and clean."""
import importlib
import shutil
import sys
from pathlib import Path

import pytest

EX = Path(__file__).resolve().parent.parent / "examples" / "riaa-preamp"


@pytest.fixture()
def tools(monkeypatch):
    monkeypatch.syspath_prepend(str(EX / "tools"))
    for m in ("design", "drawing"):
        sys.modules.pop(m, None)
    return importlib.import_module("design"), importlib.import_module("drawing")


def test_every_part_is_drawn(tools):
    design, drawing = tools
    refs = {p["ref"] for p in design.PARTS}
    assert refs == set(drawing.POS)
    assert len(refs) == len(design.PARTS)


def test_every_bom_part_has_an_mpn(tools):
    design, _ = tools
    missing = [p["ref"] for p in design.PARTS if p["kind"] not in ("TP", "H") and "MPN" not in p["fields"]]
    assert not missing


@pytest.mark.skipif(not shutil.which("kicad-cli") and not Path(
    "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli").exists(), reason="needs kicad-cli")
def test_example_passes_krb_check():
    from kicad_rulebook.checks import run
    from kicad_rulebook.project import Project
    p = Project(EX)
    assert "analog-audio" in p.domains
    report = run(p)
    assert report.ok, ([f for f in report.findings if f.severity == "error"], report.errors)
    assert len(report.ran) > 10
