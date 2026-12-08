"""Build small netlists and fake projects in code, so checks can be tested without KiCad."""
from kicad_rulebook.config import Config
from kicad_rulebook.netlist import Component, Net, Netlist, Node


def comp(ref, value="", footprint="", lib="Device", part="", **fields):
    return Component(ref=ref, value=value, footprint=footprint, lib=lib, part=part or ref.rstrip("0123456789"),
                     fields=dict(fields))


def netlist(components, nets):
    """nets: {name: [(ref, pin, pintype, pinfunction), ...]}"""
    cs = {c.ref: c for c in components}
    ns = {}
    for name, nodes in nets.items():
        net = Net(name=name)
        for nd in nodes:
            ref, pin = nd[0], nd[1]
            net.nodes.append(Node(ref, pin, nd[3] if len(nd) > 3 else "", nd[2] if len(nd) > 2 else "passive"))
        ns[name] = net
    return Netlist(cs, ns, ["/"])


class FakeProject:
    def __init__(self, n=None, board=None, config=None, pro=None):
        self.netlist = n
        self.board = board
        self.config = config or Config()
        self.pro_settings = pro or {}
        self.name = "test"
        self.has_sch = n is not None
        self.has_pcb = board is not None
        self.domains = ["core", "power", "analog-audio", "hv-tubes", "mcu-digital", "mixed-signal", "fab-assembly"]


def run(fn, project):
    return list(fn(project))
