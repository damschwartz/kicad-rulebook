from helpers import FakeProject, comp, netlist, run

from kicad_rulebook.checks import analog_audio, mcu_digital


def _mcu(extra_comps=(), extra=None):
    comps = [comp("U1", "ATtiny84A-SS", lib="MCU_Microchip_ATtiny", part="ATtiny84A-SS")] + list(extra_comps)
    nets = {"+5V": [("U1", "1", "power_in")], "GND": [("U1", "14", "power_in")],
            "/RST": [("U1", "4", "input", "~{RESET}/PB3")]}
    for k, v in (extra or {}).items():
        nets.setdefault(k, []).extend(v)
    return netlist(comps, nets)


def test_reset_pullup():
    assert run(mcu_digital.reset_pin, FakeProject(_mcu()))
    n = _mcu([comp("R1", "10k", part="R")], {"/RST": [("R1", "1")], "+5V": [("R1", "2")]})
    assert not run(mcu_digital.reset_pin, FakeProject(n))


def test_crystal_caps():
    y = comp("Y1", "16MHz", lib="Device", part="Crystal")
    n = netlist([y], {"/XI": [("Y1", "1")], "/XO": [("Y1", "2")]})
    assert len(run(mcu_digital.crystal_load_caps, FakeProject(n))) == 2
    c1, c2 = comp("C1", "22p", part="C"), comp("C2", "22p", part="C")
    n = netlist([y, c1, c2], {"/XI": [("Y1", "1"), ("C1", "1")], "/XO": [("Y1", "2"), ("C2", "1")],
                              "GND": [("C1", "2"), ("C2", "2")]})
    assert not run(mcu_digital.crystal_load_caps, FakeProject(n))


def test_i2c_pullups():
    n = netlist([comp("U1")], {"/SDA": [("U1", "1")], "/SCL": [("U1", "2")], "X": [("U1", "3")]})
    n.nets["/SDA"].nodes.append(n.nets["X"].nodes[0])
    assert run(mcu_digital.i2c_pullups, FakeProject(n))


def test_relay_flyback():
    k = comp("K1", "G6K", lib="Relay", part="G6K-2")
    n = netlist([k], {"+12V": [("K1", "1")], "/COIL": [("K1", "2")]})
    assert run(mcu_digital.relay_flyback, FakeProject(n))
    d = comp("D1", "1N4148", part="D")
    good = netlist([k, d], {"+12V": [("K1", "1"), ("D1", "1", "passive", "K")], "/COIL": [("K1", "2"), ("D1", "2", "passive", "A")]})
    assert not run(mcu_digital.relay_flyback, FakeProject(good))
    bad = netlist([k, d], {"+12V": [("K1", "1"), ("D1", "2", "passive", "A")], "/COIL": [("K1", "2"), ("D1", "1", "passive", "K")]})
    assert run(mcu_digital.relay_flyback, FakeProject(bad))


def test_floating_cmos_input():
    u = comp("U2", "CD4011", lib="4xxx", part="4011")
    n = netlist([u], {"unconnected-(U2-Pad5)": [("U2", "5", "input")]})
    assert run(mcu_digital.floating_inputs, FakeProject(n))


def test_small_cap_dielectric():
    n = netlist([comp("C1", "100p", part="C"), comp("C2", "100p C0G", part="C")],
                {"/A": [("C1", "1"), ("C2", "1")], "/B": [("C1", "2"), ("C2", "2")]})
    out = run(analog_audio.small_cap_dielectric, FakeProject(n))
    assert out and out[0].refs == ["C1"]


def test_opamp_output_to_connector():
    u = comp("U1", "NE5532", lib="Amplifier_Operational", part="NE5532")
    j = comp("J1", "OUT", lib="Connector", part="Conn_01x02")
    n = netlist([u, j], {"/OUT": [("U1", "1", "output"), ("J1", "1")]})
    assert run(analog_audio.opamp_output_to_connector, FakeProject(n))
