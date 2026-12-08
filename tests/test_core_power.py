from helpers import FakeProject, comp, netlist, run

from kicad_rulebook.checks import core, power


def test_shorted_two_terminal():
    n = netlist([comp("C1", "100n", part="C"), comp("R1", "10k", part="R")],
                {"+5V": [("C1", "1"), ("C1", "2"), ("R1", "1")], "/A": [("R1", "2")]})
    out = run(core.shorted_two_terminal, FakeProject(n))
    assert len(out) == 1 and out[0].refs == ["C1"] and out[0].rule == "PWR-002"


def test_local_labels_across_sheets():
    n = netlist([comp("R1"), comp("R2")], {"/a/SIG": [("R1", "1")], "/b/SIG": [("R2", "1")]})
    assert run(core.local_labels_across_sheets, FakeProject(n))
    n = netlist([comp("R1"), comp("R2")], {"SIG": [("R1", "1"), ("R2", "1")]})
    assert not run(core.local_labels_across_sheets, FakeProject(n))


def test_netclass_pattern_unused():
    n = netlist([comp("Q1")], {"Net-(Q1-D)": [("Q1", "1")]})
    pro = {"net_settings": {"netclass_patterns": [{"pattern": "/CSW/AMP_OUT", "netclass": "Power"}]}}
    assert run(core.netclass_patterns_unused, FakeProject(n, pro=pro))
    n = netlist([comp("Q1")], {"/CSW/AMP_OUT": [("Q1", "1")]})
    assert not run(core.netclass_patterns_unused, FakeProject(n, pro=pro))


def test_diode_on_sot23():
    bad = comp("D1", "BAT54", "Package_TO_SOT_SMD:SOT-23", part="D")
    good = comp("D1", "BAT54", "Package_TO_SOT_SMD:SOT-23", lib="Diode", part="BAT54")
    assert run(core.diode_on_sot23, FakeProject(netlist([bad], {})))
    assert not run(core.diode_on_sot23, FakeProject(netlist([good], {})))


def _ic(with_cap):
    comps = [comp("U1", "TL072", lib="Amplifier_Operational", part="TL072")]
    nets = {"+15V": [("U1", "8", "power_in")], "GND": [("U1", "4", "power_in")]}
    if with_cap:
        comps.append(comp("C1", "100n", part="C"))
        nets["+15V"].append(("C1", "1"))
        nets["GND"].append(("C1", "2"))
    return netlist(comps, nets)


def test_decoupling_topology():
    assert run(power.ic_without_decoupling, FakeProject(_ic(False)))
    assert not run(power.ic_without_decoupling, FakeProject(_ic(True)))


def test_electrolytic_polarity():
    cp = comp("C1", "100u", "Capacitor_THT:CP_Radial_D8.0mm_P3.50mm", part="C_Polarized")
    rev = netlist([cp], {"-15V": [("C1", "1")], "GND": [("C1", "2")]})
    ok = netlist([cp], {"GND": [("C1", "1")], "-15V": [("C1", "2")]})
    assert run(power.electrolytic_polarity, FakeProject(rev))
    assert not run(power.electrolytic_polarity, FakeProject(ok))


def test_voltage_rating():
    f = comp("F1", "Polyfuse 16V", part="Polyfuse")
    n = netlist([f], {"+24V": [("F1", "1")], "+24V_F": [("F1", "2")]})
    assert run(power.voltage_rating, FakeProject(n))
    c = comp("C1", "47u 50V", part="C_Polarized")
    n = netlist([c], {"+24V": [("C1", "1")], "GND": [("C1", "2")]})
    assert not run(power.voltage_rating, FakeProject(n))


def test_to92_narrow():
    q = comp("Q1", "BC547", "Package_TO_SOT_THT:TO-92_Inline", part="Q_NPN")
    assert run(core.to92_narrow, FakeProject(netlist([q], {})))
    q.footprint = "Package_TO_SOT_THT:TO-92_Inline_Wide"
    assert not run(core.to92_narrow, FakeProject(netlist([q], {})))
