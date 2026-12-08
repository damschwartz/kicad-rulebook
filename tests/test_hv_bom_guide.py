import pytest
from helpers import comp, netlist

from kicad_rulebook import bom
from kicad_rulebook.assembly.guide import colour_code, ohms
from kicad_rulebook.checks.hv_tubes import ipc_spacing
from kicad_rulebook.netlist import rail_voltage


def test_ipc_table():
    assert ipc_spacing(300, "B4") == 0.4
    assert ipc_spacing(300, "B2") == 1.25
    assert ipc_spacing(40, "B2") == 0.6
    assert ipc_spacing(600, "B4") == pytest.approx(0.8 + 100 * 0.00305)


def test_rail_voltage():
    assert rail_voltage("+15V") == 15 and rail_voltage("-15V") == 15
    assert rail_voltage("+3V3") == 3.3 and rail_voltage("/x/+5V") == 5
    assert rail_voltage("GND") is None


def test_colour_code():
    assert ohms("4k7") == 4700 and ohms("2k37") == 2370 and ohms("1R5") == 1.5 and ohms("3.3Meg") == 3.3e6
    assert colour_code("4k7", "en") == "yellow-violet-black-brown-brown"
    assert colour_code("22R", "en") == "red-red-black-gold-brown"
    assert colour_code("10k", "es", bands=4) == "marrón-negro-naranja-oro"


def test_bom_and_mouser_quantity_first():
    cs = [comp("R1", "10k", "Resistor_SMD:R_0805_2012Metric", part="R", MPN="RC0805FR-0710KL"),
          comp("R2", "10k", "Resistor_SMD:R_0805_2012Metric", part="R", MPN="RC0805FR-0710KL"),
          comp("H1", "MountingHole", part="MountingHole")]
    lines = bom.build(netlist(cs, {}))
    assert len(lines) == 1 and lines[0].qty == 2 and lines[0].smd
    m = bom.to_mouser(lines, boards=3).splitlines()
    assert m[0].startswith("Quantity,") and m[1].startswith("6,")


def test_fab_layers_follow_the_board():
    from kicad_rulebook.fab.gerbers import layers_for
    assert layers_for(["F.Cu", "B.Cu"]).split(",")[:2] == ["F.Cu", "B.Cu"]
    four = layers_for(["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]).split(",")
    assert {"In1.Cu", "In2.Cu", "Edge.Cuts", "F.Mask", "B.Mask"} <= set(four)
    assert layers_for([]).startswith("F.Cu,B.Cu,")
