"""Schematic drawing of design.py: symbol positions, wires and power ports.

Units of 1.27 mm (the 50 mil schematic grid); x grows right, y grows down. The drawing is independent of the
netlist in design.py on purpose: gen_sch.py checks one against the other through KiCad's own netlist export.
"""

POS = {}      # ref -> (x, y, rotation, mirror)
WIRES = []    # polylines
PORTS = []    # (symbol, x, y): power:+15V, power:-15V, power:GND, power:PWR_FLAG
TEXT = []     # (x, y, text)


LABEL_LEFT = set()   # two-pin vertical parts whose text goes on the left


def at(ref, x, y, rot=0, mirror=None, left=False):
    POS[ref] = (x, y, rot, mirror)
    if left:
        LABEL_LEFT.add(ref)


def wire(*pts):
    WIRES.append(list(pts))


def port(sym, x, y):
    PORTS.append((sym, x, y))


def stage(p, X, feedback):
    """One amplifier, origin at the Q1 base. Rails: VD at y = -24, VN at y = 60."""
    def P(x, y):
        return (x + X, y)

    def A(ref, x, y, rot=0, mirror=None, left=False):
        at(ref, x + X, y, rot, mirror, left)

    def W(*pts):
        wire(*[P(*q) for q in pts])

    r = lambda k: f"R{p}{k:02d}"
    c = lambda k: f"C{p}{k:02d}"
    # supply filters and rails
    A(r(1), -33, -24, 90)
    port("+15V", *P(-40, -24))
    W((-40, -24), (-36, -24))
    W((-30, -24), (26, -24))
    A(c(1), -27, -21)
    port("GND", *P(-27, -18))
    A(r(2), -33, 60, 90)
    port("-15V", *P(-40, 60))
    W((-40, 60), (-36, 60))
    W((-30, 60), (42, 60))
    A(c(2), -27, 63, 180)
    port("GND", *P(-27, 66))
    # input bias and base stopper
    A(r(4), -16, -17)
    W((-16, -24), (-16, -20))
    W((-16, -14), (-16, 3))
    A(r(5), -16, 6)
    port("GND", *P(-16, 9))
    A(r(6), -11, 0, 90)
    W((-16, 0), (-14, 0))
    W((-8, 0), (-4, 0))
    A(c(5), -6, 5)
    W((-6, 0), (-6, 2))
    port("GND", *P(-6, 8))
    # Q1, collector load, Q2 (PNP, emitter up), Miller C
    A(f"Q{p}01", 0, 0)
    A(r(7), 2, -17)
    W((2, -24), (2, -20))
    W((2, -14), (2, -4))
    A(f"Q{p}02", 12, -14, 0, "x")
    W((2, -14), (8, -14))
    W((14, -18), (14, -24))
    A(c(6), 8, -6, 90)
    W((2, -6), (5, -6))
    W((11, -6), (14, -6))
    W((14, -10), (14, 0), (20, 0))
    # Q3 emitter follower, bootstrapped load
    A(f"Q{p}03", 24, 0)
    W((26, -4), (26, -24))
    A(r(8), 14, 7, left=True)
    W((14, 0), (14, 4))
    A(r(9), 14, 16, left=True)
    W((14, 10), (14, 13))
    W((14, 19), (14, 60))
    A(c(7), 20, 12, 270)
    W((14, 12), (17, 12))
    W((23, 12), (26, 12))
    W((26, 4), (26, 48))
    W((26, 16), (42, 16), (42, 18))
    # Q4 current sink
    A(f"Q{p}04", 40, 22)
    A(r(11), 42, 30)
    W((42, 26), (42, 27))
    W((42, 33), (42, 60))
    A(f"D{p}01", 36, 30, 90, left=True)
    W((36, 22), (36, 27))
    A(f"D{p}02", 36, 39, 90, left=True)
    W((36, 33), (36, 36))
    W((36, 42), (36, 60))
    A(r(10), 31, 22, 90)
    port("GND", *P(28, 22))
    W((34, 22), (36, 22))
    # feedback: E (x = 2) to OUT (x = 26) at y = 40 and 48; to GND on the left
    W((2, 4), (2, 48))
    W((2, 40), (-16, 40))
    A(r(14), -6, 43)
    port("GND", *P(-6, 46))
    A(r(15), -16, 43)
    A(c(9), -16, 50, left=True)
    W((-16, 46), (-16, 47))
    port("GND", *P(-16, 53))
    feedback(A, W)
    return P(42, 16), P(-16, 0)          # output and input points


def fb1(A, W):
    A("R112", 8, 40, 90)                  # Ra
    W((2, 40), (5, 40))
    W((11, 40), (26, 40))
    A("R113", 6, 48, 90)                  # Rb
    W((2, 48), (3, 48))
    A("C108", 20, 48, 90)                 # Ca
    W((9, 48), (17, 48))
    W((23, 48), (26, 48))


def fb2(A, W):
    A("R212", 8, 40, 90)
    W((2, 40), (5, 40))
    W((11, 40), (26, 40))
    A("C208", 8, 48, 90)
    W((2, 48), (5, 48))
    W((11, 48), (26, 48))


X2 = 126
out1, in1 = stage(1, 0, fb1)
out2, in2 = stage(2, X2, fb2)

# MM input: J1, load, coupling
at("J1", -60, 0, 0, "y")
wire((-56, 0), (-27, 0))
wire((-56, 2), (-53, 2))
port("GND", -53, 2)
at("C103", -46, 3)
port("GND", -46, 6)
at("R103", -36, 3)
port("GND", -36, 6)
at("C104", -24, 0, 270)
wire((-21, 0), in1)

# passive 75 us between the stages
at("C110", 54, 16, 270)
wire(out1, (51, 16))
at("R116", 62, 16, 90)
wire((57, 16), (59, 16))
wire((65, 16), (88, 16), (88, 0), in2)
at("C111", 70, 19)
port("GND", 70, 22)
at("C112", 79, 19)
port("GND", 79, 22)

# output
at("C210", X2 + 54, 16, 90)
wire(out2, (X2 + 51, 16))
at("R216", X2 + 62, 16, 90)
wire((X2 + 57, 16), (X2 + 59, 16))
wire((X2 + 65, 16), (X2 + 80, 16))
at("R217", X2 + 70, 19)
port("GND", X2 + 70, 22)
at("TP4", X2 + 74, 16)
at("J2", X2 + 84, 16)
wire((X2 + 80, 18), (X2 + 78, 18))
port("GND", X2 + 78, 18)

# power entry
at("J3", -60, 86, 0, "y")
wire((-56, 84), (-52, 84), (-52, 78), (-8, 78))
wire((-56, 86), (-8, 86))
wire((-56, 88), (-52, 88), (-52, 94), (-8, 94))
at("C1", -46, 81)
at("C3", -34, 81)
at("C2", -46, 91)
at("C4", -34, 91)
for x in (-46, -34):
    wire((x, 84), (x, 86))
    wire((x, 86), (x, 88))
at("TP1", -22, 78)
at("TP2", -22, 86)
at("TP3", -22, 94)
port("+15V", -8, 78)
port("GND", -8, 86)
port("-15V", -8, 94)
port("PWR_FLAG", -14, 78)
port("PWR_FLAG", -14, 86)
port("PWR_FLAG", -14, 94)
for i in range(4):
    at(f"H{i + 1}", 10 + 8 * i, 90)

TEXT += [
    (-60, -44, "Discrete RIAA phono preamp (MM), one channel. 43 dB at 1 kHz; RIAA within ±0.1 dB, 20 Hz–20 kHz (simulated)."),
    (-60, -41, "Stage 1: 3180/318 µs in the feedback (R112, R113, C108).  75 µs: R116 + stage-2 bias (330k || 100k) into C111 + C112."),
    (-60, -38, "Stage 2: flat, gain 1 + R212/R214 = 2.5 DC, 1 + R212/(R214 || R215) = 5.7 AC."),
    (-60, 106, "Power: ±15 V regulated. Each stage has its own 47 Ω / 220 µF filter (VD, VN)."),
]
