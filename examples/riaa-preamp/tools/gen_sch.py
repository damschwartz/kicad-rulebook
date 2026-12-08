"""Write riaa-preamp.kicad_sch from design.py + drawing.py and check it.

  python tools/gen_sch.py            (from examples/riaa-preamp; needs KiCad 8+ for its symbol library and kicad-cli)

Checks: every symbol pin lands on a wire end or another pin; KiCad's exported netlist has exactly the nets of
design.py (same pins grouped together); ERC is clean.
"""
import os
import re
import subprocess
import sys
import uuid
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "..", "..", "src"))
import design  # noqa: E402
import drawing  # noqa: E402
from kicad_rulebook import kicad, sexpr, sheet_layout  # noqa: E402

NAME = "riaa-preamp"
U = 1.27
SYMDIRS = [os.environ.get("KICAD_SYMBOL_DIR", ""), "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols",
           "/usr/share/kicad/symbols", r"C:\Program Files\KiCad\10.0\share\kicad\symbols"]
NS = uuid.UUID("5f1c8a52-7d4e-4b1a-9a0e-3c2b6d8e1f00")      # fixed namespace: stable uuids between runs


def uid(*key):
    return str(uuid.uuid5(NS, "/".join(map(str, key))))


def symdir():
    for d in SYMDIRS:
        if d and os.path.isdir(d):
            return d
    sys.exit("KiCad symbol library not found: set KICAD_SYMBOL_DIR")


def raw_symbol(lib, name):
    """Text of one symbol in a .kicad_sym, renamed lib:name."""
    text = open(os.path.join(symdir(), lib + ".kicad_sym"), encoding="utf-8").read()
    i = text.index(f'\n\t(symbol "{name}"\n')
    depth, j, instr = 0, i + 1, False
    while True:
        ch = text[j]
        if instr:
            if ch == "\\":
                j += 1
            elif ch == '"':
                instr = False
        elif ch == '"':
            instr = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                break
        j += 1
    body = text[i + 1:j + 1]
    return body.replace(f'(symbol "{name}"', f'(symbol "{lib}:{name}"', 1)


def lib_pins(raw):
    """{number: (x, y)} in library units (mm, y up)."""
    tree = sexpr.parse(raw)
    out = {}
    for n in sexpr.walk(tree):
        if sexpr.tag(n) == "pin":
            a = sexpr.child(n, "at")
            out[sexpr.value(n, "number")] = (float(a[1]), float(a[2]))
    return out


def place(pt, x, y, rot, mirror):
    """Library point (mm, y up) -> sheet point (mm, y down) for a symbol at (x, y) mm."""
    px, py = pt[0], -pt[1]
    if mirror == "x":
        py = -py
    elif mirror == "y":
        px = -px
    c, s = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[rot]
    return (round(x + px * c + py * s, 3), round(y - px * s + py * c, 3))


def fmt(v):
    return f"{v:.4f}".rstrip("0").rstrip(".")


def eff(hide=False, justify=None):
    j = f" (justify {justify})" if justify else ""
    return f"(effects (font (size 1.27 1.27)){j}{' (hide yes)' if hide else ''})"


def prop(name, val, x, y, hide=False, justify=None, angle=0):
    val = val.replace('"', '\\"')
    return f'(property "{name}" "{val}" (at {fmt(x)} {fmt(y)} {angle}) {eff(hide, justify)})'


def body_box(raw, lid, x, y, rot, mir):
    """Outline of the symbol's body on the sheet (mm), from the library graphics."""
    lib = sheet_layout._Lib(sexpr.parse(f"(kicad_sch (lib_symbols {raw}))"))
    pts, _ = lib.shapes(lid, 1)
    pl = [place(q, x, y, rot, mir) for q in pts] or [(x, y)]
    return (min(p[0] for p in pl), min(p[1] for p in pl), max(p[0] for p in pl), max(p[1] for p in pl))


GAP, TH = 0.8, 0.64          # text clearance from the body, half text height (mm)


def label_pos(kind, box, pins, left=False):
    """Reference and value positions next to the body: (x, y, justify) each."""
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    xs = [p[0] for p in pins.values()]
    if kind in ("NPN", "PNP"):
        return (box[2] + GAP, cy - 1.27, "left"), (box[2] + GAP, cy + 1.27, "left")
    if kind == "TP":
        return (box[2] + GAP, cy, "left"), (box[2] + GAP, cy + 2.54, "left")
    if kind in ("J2", "J3", "H") or len(set(xs)) > 1:          # text above and below
        return (cx, box[1] - GAP - TH, None), (cx, box[3] + GAP + TH, None)
    if left:
        return (box[0] - GAP, cy - 1.27, "right"), (box[0] - GAP, cy + 1.27, "right")
    return (box[2] + GAP, cy - 1.27, "left"), (box[2] + GAP, cy + 1.27, "left")


def build(dx, dy):
    libs, libpins = {}, {}
    for kind, lid in design.SYM.items():
        lib, name = lid.split(":")
        libs[lid] = raw_symbol(lib, name)
        libpins[kind] = lib_pins(libs[lid])
    for p in ("+15V", "-15V", "GND", "PWR_FLAG"):
        libs[f"power:{p}"] = raw_symbol("power", p)

    root = uid("root")
    path = f"/{root}"
    body, pinpts = [], {}                              # pinpts: (ref, pin) -> sheet point (mm)
    for prt in design.PARTS:
        ref, kind = prt["ref"], prt["kind"]
        if ref not in drawing.POS:
            sys.exit(f"{ref} has no position in drawing.py")
        gx, gy, rot, mir = drawing.POS[ref]
        x, y = gx * U, gy * U
        pins = {n: place(pt, x, y, rot, mir) for n, pt in libpins[kind].items()}
        for n, pt in pins.items():
            pinpts[(ref, n)] = pt
        box = body_box(libs[design.SYM[kind]], design.SYM[kind], x, y, rot, mir)
        (rx, ry, rj), (vx, vy, vj) = label_pos(kind, box, pins, ref in drawing.LABEL_LEFT)
        ang = rot if rot in (90, 270) else 0       # KiCad turns field text with the symbol: undo it
        if rot in (90, 180):                        # ... and its justification
            sw = {"left": "right", "right": "left", None: None}
            rj, vj = sw[rj], sw[vj]
        fields = [prop("Reference", ref, rx, ry, justify=rj, angle=ang),
                  prop("Value", prt["value"], vx, vy, hide=kind in ("TP", "H"), justify=vj, angle=ang),
                  prop("Footprint", prt["fp"], x, y, hide=True), prop("Datasheet", "", x, y, hide=True)]
        for k, v in prt["fields"].items():
            fields.append(prop(k, v, x, y, hide=True))
        mirror = f" (mirror {mir})" if mir else ""
        bom = "no" if kind in ("TP", "H") else "yes"
        pin_s = " ".join(f'(pin "{n}" (uuid "{uid(ref, "pin", n)}"))' for n in libpins[kind])
        body.append(
            f'(symbol (lib_id "{design.SYM[kind]}") (at {fmt(x)} {fmt(y)} {rot}){mirror} (unit 1) (body_style 1) '
            f'(exclude_from_sim no) (in_bom {bom}) (on_board yes) (in_pos_files yes) (dnp no) '
            f'(uuid "{uid(ref)}") {" ".join(fields)} {pin_s} '
            f'(instances (project "{NAME}" (path "{path}" (reference "{ref}") (unit 1)))))')
    known = set(drawing.POS) - {p["ref"] for p in design.PARTS}
    if known:
        sys.exit(f"drawing.py places parts that design.py lacks: {sorted(known)}")

    # power ports
    portpts = []
    for i, (sym, gx, gy) in enumerate(drawing.PORTS):
        x, y = gx * U, gy * U
        portpts.append((x, y))
        ref = f"#FLG{i + 1:02d}" if sym == "PWR_FLAG" else f"#PWR{i + 1:02d}"
        vy = y + 4.45 if sym in ("GND", "-15V") else y - 3.81
        fields = [prop("Reference", ref, x, y, hide=True), prop("Value", sym, x, vy, hide=(sym == "PWR_FLAG")),
                  prop("Footprint", "", x, y, hide=True), prop("Datasheet", "", x, y, hide=True)]
        body.append(
            f'(symbol (lib_id "power:{sym}") (at {fmt(x)} {fmt(y)} 0) (unit 1) (body_style 1) (exclude_from_sim no) '
            f'(in_bom no) (on_board yes) (in_pos_files yes) (dnp no) (uuid "{uid("port", i)}") {" ".join(fields)} '
            f'(pin "1" (uuid "{uid("port", i, "pin")}")) '
            f'(instances (project "{NAME}" (path "{path}" (reference "{ref}") (unit 1)))))')

    # wires: split every segment at points that land inside it, then junctions where 3+ things meet
    pts_all = [tuple(v) for v in pinpts.values()] + portpts
    segs = []
    for pl in drawing.WIRES:
        pl = [(a * U, b * U) for a, b in pl]
        segs += list(zip(pl, pl[1:]))
    ends = {p for s in segs for p in s}
    cand = ends | set(pts_all)

    def on(p, a, b):
        if a[0] == b[0] == p[0]:
            return min(a[1], b[1]) < p[1] < max(a[1], b[1])
        if a[1] == b[1] == p[1]:
            return min(a[0], b[0]) < p[0] < max(a[0], b[0])
        return False

    split = []
    for a, b in segs:
        if a[0] != b[0] and a[1] != b[1]:
            sys.exit(f"diagonal wire {a} {b}")
        inner = sorted([p for p in cand if on(p, a, b)], key=lambda p: abs(p[0] - a[0]) + abs(p[1] - a[1]))
        chain = [a] + inner + [b]
        split += list(zip(chain, chain[1:]))
    count = defaultdict(int)
    for a, b in split:
        count[(round(a[0], 3), round(a[1], 3))] += 1
        count[(round(b[0], 3), round(b[1], 3))] += 1
    for p in pts_all:
        count[(round(p[0], 3), round(p[1], 3))] += 1
    for i, (a, b) in enumerate(split):
        body.append(f'(wire (pts (xy {fmt(a[0])} {fmt(a[1])}) (xy {fmt(b[0])} {fmt(b[1])})) '
                    f'(stroke (width 0) (type default)) (uuid "{uid("w", i)}"))')
    for p, k in sorted(count.items()):
        if k >= 3:
            body.append(f'(junction (at {fmt(p[0])} {fmt(p[1])}) (diameter 0) (color 0 0 0 0) (uuid "{uid("j", p)}"))')
    # every pin must land on a wire end or another pin / port
    loose = [f"{r}.{n}" for (r, n), p in pinpts.items()
             if count[(round(p[0], 3), round(p[1], 3))] < 2 and design_pin_used(r, n)]
    if loose:
        sys.exit(f"pins not connected in the drawing: {loose}")
    for i, (gx, gy, t) in enumerate(drawing.TEXT):
        body.append(f'(text "{t}" (exclude_from_sim no) (at {fmt(gx * U)} {fmt(gy * U)} 0) '
                    f'{eff(justify="left bottom")} (uuid "{uid("t", i)}"))')

    head = (f'(kicad_sch (version 20250114) (generator "riaa_gen_sch") (generator_version "1.0") '
            f'(uuid "{root}") (paper "A3") '
            f'(title_block (title "Discrete RIAA phono preamp (MM)") (rev "1") '
            f'(comment 1 "kicad-rulebook example. Generated by tools/gen_sch.py from tools/design.py"))'
            f'(lib_symbols {" ".join(libs.values())})')
    tail = '(sheet_instances (path "/" (page "1"))) (embedded_fonts no))'
    return head + "\n" + shift("\n".join(body), dx, dy) + "\n" + tail + "\n"


def design_pin_used(ref, pin):
    return any(p["ref"] == ref and pin in p["pins"] for p in design.PARTS)


def shift(text, dx, dy):
    """Move every coordinate so the drawing sits on the page (the drawing has negative coordinates)."""
    def at(m):
        return f"({m.group(1)} {fmt(float(m.group(2)) + dx)} {fmt(float(m.group(3)) + dy)}"
    return re.sub(r"\((at|xy) (-?[\d.]+) (-?[\d.]+)", at, text)


def compare(net_xml):
    """KiCad netlist == design.py: same sets of pins, whatever the names."""
    import xml.etree.ElementTree as ET
    got = []
    for net in ET.parse(net_xml).getroot().iter("net"):
        pins = frozenset((n.get("ref"), n.get("pin")) for n in net.iter("node")
                         if not n.get("ref").startswith("#"))
        if pins:
            got.append((net.get("name"), pins))
    want = defaultdict(set)
    for p in design.PARTS:
        for pin, net in p["pins"].items():
            want[net].add((p["ref"], pin))
    want = {k: frozenset(v) for k, v in want.items()}
    gotsets = {s for _, s in got}
    bad = [f"design net {k}: {sorted(v)}" for k, v in want.items() if v not in gotsets]
    bad += [f"KiCad net {n}: {sorted(s)}" for n, s in got if s not in set(want.values())]
    return bad


def centre_offset(sch):
    """How far to move the drawing so it is centred: in the band above the title block if it fits, else in the frame
    (the same target as rule SCH-005)."""
    sh = sheet_layout.load(sch)[0]
    box, f, tb = sh.drawing_box(), sh.frame, sh.title_block
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    ty = (f[1] + tb[1]) / 2 if tb and box[3] - box[1] + 10 < tb[1] - f[1] else (f[1] + f[3]) / 2
    return (f[0] + f[2]) / 2 - cx, ty - cy


def main():
    sch = os.path.join(ROOT, NAME + ".kicad_sch")
    dx, dy = 80 * U, 56 * U
    open(sch, "w").write(build(dx, dy))
    mx, my = centre_offset(sch)
    dx, dy = dx + round(mx / U) * U, dy + round(my / U) * U         # stay on the 1.27 mm grid
    open(sch, "w").write(build(dx, dy))
    cli = kicad.find_cli()
    xml = os.path.join(HERE, "_netlist.xml")
    subprocess.run([cli, "sch", "export", "netlist", "--format", "kicadxml", "-o", xml, sch], check=True,
                   capture_output=True)
    bad = compare(xml)
    os.remove(xml)
    if bad:
        print("netlist differs from design.py:\n  " + "\n  ".join(bad))
        sys.exit(1)
    print(f"{sch}: {len(design.PARTS)} parts, netlist = design.py")
    # the same checks a user runs: ERC and the drawing rules
    from kicad_rulebook.checks import run
    from kicad_rulebook.project import Project
    rep = run(Project(ROOT), only=["CORE-005", "CORE-014", "SCH-004", "SCH-005", "SCH-026", "SCH-027"])
    for f in rep.findings:
        print(f"  {f.rule} {f.message}")
    for name, err in rep.errors:
        print(f"  {name}: {err}")
    if rep.findings or rep.errors:
        sys.exit(f"{len(rep.findings)} finding(s): fix drawing.py")
    print("ERC clean, no text overlaps, drawing centred, notes clear")


if __name__ == "__main__":
    main()
