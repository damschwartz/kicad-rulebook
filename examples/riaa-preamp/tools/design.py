"""Discrete RIAA phono preamp (MM), one channel: the single source of truth.

Every part is listed once with its pins, nets, footprint and drawing position. From this file:
  * spice()     -> ngspice netlist (simulation)
  * gen_sch.py  -> riaa-preamp.kicad_sch (drawn with wires, standard KiCad symbols; drawing in drawing.py)
and the drawn schematic is checked against this netlist (rule SCH-024: drawing = netlist = simulation).

Circuit: two copies of a classic three-transistor discrete amplifier (NPN input, PNP gain stage with Miller
capacitor and bootstrapped load, NPN emitter follower with a current-sink pull-down, series-shunt feedback).
  stage 1: 3180 us / 318 us of the RIAA curve in the feedback network (with the "+1" of a non-inverting stage
           included in the values), MM input load 47k || 100p
  75 us:   passive RC (R116 into C111+C112), with the 77k bias network of stage 2 counted as part of the R
  stage 2: flat gain, x5.7 (+15 dB)
Simulated: 43.3 dB at 1 kHz, RIAA error within +/-0.09 dB from 20 Hz to 20 kHz, THD 0.004 % at 5 mV in.
"""

U = 1.27

# footprints
FP_R = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal"
FP_CD = "Capacitor_THT:C_Disc_D3.8mm_W2.6mm_P2.50mm"
FP_CF = "Capacitor_THT:C_Rect_L7.2mm_W4.5mm_P5.00mm_FKS2_FKP2_MKS2_MKP2"
FP_CP5 = "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm"
FP_CP6 = "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm"
FP_CP8 = "Capacitor_THT:CP_Radial_D8.0mm_P3.50mm"
FP_CP12 = "Capacitor_THT:CP_Radial_D12.5mm_P5.00mm"
FP_Q = "Package_TO_SOT_THT:TO-92_Inline_Wide"
FP_D = "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal"
FP_J2 = "Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical"
FP_J3 = "Connector_JST:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical"
FP_TP = "TestPoint:TestPoint_THTPad_D2.0mm_Drill1.0mm"
FP_H = "MountingHole:MountingHole_3.2mm_M3"

# symbol -> (library id, spice letter)
SYM = {
    "R": "Device:R", "C": "Device:C", "CP": "Device:C_Polarized", "D": "Device:D",
    "NPN": "Transistor_BJT:Q_NPN_EBC", "PNP": "Transistor_BJT:Q_PNP_EBC",
    "J2": "Connector_Generic:Conn_01x02", "J3": "Connector_Generic:Conn_01x03",
    "TP": "Connector:TestPoint", "H": "Mechanical:MountingHole",
}

# part: ref, kind, value, {pin: net}, footprint, extra fields (MPN, ...)
PARTS = []


def part(ref, kind, value, pins, fp, **fields):
    PARTS.append(dict(ref=ref, kind=kind, value=value, pins=pins, fp=fp, fields=fields))


def stage(p, X, v):
    """One discrete amplifier. p = 1 or 2 (reference hundreds), X = x offset, v = values that differ."""
    n = lambda s: f"{s}{p}"
    VD, VN, B = n("VD"), n("VN"), n("B")
    R = lambda k: f"R{p}{k:02d}"
    C = lambda k: f"C{p}{k:02d}"
    # supply filter per stage
    part(R(1), "R", "47", {"1": "+15V", "2": VD}, FP_R)
    part(C(1), "CP", "220u 25V", {"1": VD, "2": "GND"}, FP_CP8)
    part(R(2), "R", "47", {"1": "-15V", "2": VN}, FP_R)
    part(C(2), "CP", "220u 25V", {"1": "GND", "2": VN}, FP_CP8)
    # input bias
    part(R(4), "R", v["R04"], {"1": VD, "2": n("BA")}, FP_R)
    part(R(5), "R", "100k", {"1": n("BA"), "2": "GND"}, FP_R)
    part(R(6), "R", "10", {"1": n("BA"), "2": B}, FP_R)
    part(C(5), "C", "100p C0G", {"1": B, "2": "GND"}, FP_CD)
    # Q1 input, Q2 gain stage, Miller C, bootstrapped load
    part(f"Q{p}01", "NPN", "2N5210", {"1": n("E"), "2": B, "3": n("C1N")}, FP_Q)
    part(R(7), "R", "560", {"1": VD, "2": n("C1N")}, FP_R)
    part(f"Q{p}02", "PNP", "2N3906", {"1": VD, "2": n("C1N"), "3": n("VAS")}, FP_Q)
    part(C(6), "C", "47p C0G", {"1": n("C1N"), "2": n("VAS")}, FP_CD)
    part(R(8), "R", "2.7k", {"1": n("VAS"), "2": n("BS")}, FP_R)
    part(R(9), "R", "3.3k", {"1": n("BS"), "2": VN}, FP_R)
    part(C(7), "CP", "47u 25V", {"1": v["C07+"], "2": v["C07-"]}, FP_CP5)
    # Q3 emitter follower, Q4 current sink
    part(f"Q{p}03", "NPN", "2N4401", {"1": n("OUT"), "2": n("VAS"), "3": VD}, FP_Q)
    part(f"Q{p}04", "NPN", "2N4401", {"1": n("QE"), "2": n("QB"), "3": n("OUT")}, FP_Q)
    part(R(10), "R", "13k", {"1": "GND", "2": n("QB")}, FP_R)
    part(f"D{p}01", "D", "1N4148", {"1": n("DM"), "2": n("QB")}, FP_D)
    part(f"D{p}02", "D", "1N4148", {"1": VN, "2": n("DM")}, FP_D)
    part(R(11), "R", "68", {"1": n("QE"), "2": VN}, FP_R)
    # feedback: E -> GND (DC: R14; AC: R15 + C9), E -> OUT (stage-specific network)
    part(R(14), "R", v["R14"], {"1": n("E"), "2": "GND"}, FP_R)
    part(R(15), "R", v["R15"], {"1": n("E"), "2": n("G")}, FP_R)
    part(C(9), "CP", v["C09"], {"1": n("G"), "2": "GND"}, v["C09fp"])


# ---- stage 1: RIAA 3180/318 us in the feedback -----------------------------------------------------------------
stage(1, 0, {"R04": "330k", "R14": "2.7k", "R15": "47.5", "C09": "2200u 16V", "C09fp": FP_CP12,
             "C07+": "OUT1", "C07-": "BS1"})
part("R112", "R", "13.0k", {"1": "E1", "2": "OUT1"}, FP_R)          # Ra
part("R113", "R", "1.40k", {"1": "E1", "2": "FB1"}, FP_R)           # Rb
part("C108", "C", "220n film", {"1": "FB1", "2": "OUT1"}, FP_CF)     # Ca
# MM input: J1, 47k total load (R103 || 330k || 100k), 100p, coupling C104
part("J1", "J2", "IN", {"1": "IN", "2": "GND"}, FP_J2)
part("R103", "R", "120k", {"1": "IN", "2": "GND"}, FP_R)
part("C103", "C", "100p C0G", {"1": "IN", "2": "GND"}, FP_CD)
part("C104", "CP", "10u 50V", {"1": "BA1", "2": "IN"}, FP_CP5)
# passive 75 us: C110 (DC block), R116 into C111 + C112; stage 2's 330k || 100k is part of the R
part("C110", "CP", "47u 25V", {"1": "O1C", "2": "OUT1"}, FP_CP5)
part("R116", "R", "7.5k", {"1": "O1C", "2": "BA2"}, FP_R)
part("C111", "C", "10n film", {"1": "BA2", "2": "GND"}, FP_CF)
part("C112", "C", "820p C0G", {"1": "BA2", "2": "GND"}, FP_CD)

# ---- stage 2: flat x5.7 -------------------------------------------------------------------------------------------
X2 = 104
stage(2, X2, {"R04": "330k", "R14": "1.5k", "R15": "680", "C09": "470u 16V", "C09fp": FP_CP8,
              "C07+": "OUT2", "C07-": "BS2"})
part("R212", "R", "2.2k", {"1": "E2", "2": "OUT2"}, FP_R)
part("C208", "C", "220p C0G", {"1": "E2", "2": "OUT2"}, FP_CD)
part("C210", "CP", "47u 25V", {"1": "OUT2", "2": "OC"}, FP_CP5)
part("R216", "R", "100", {"1": "OC", "2": "OUT"}, FP_R)
part("R217", "R", "100k", {"1": "OUT", "2": "GND"}, FP_R)
part("J2", "J2", "OUT", {"1": "OUT", "2": "GND"}, FP_J2)

# ---- power entry ----------------------------------------------------------------------------------------------------
part("J3", "J3", "±15V", {"1": "+15V", "2": "GND", "3": "-15V"}, FP_J3)
part("C1", "CP", "100u 25V", {"1": "+15V", "2": "GND"}, FP_CP6)
part("C2", "CP", "100u 25V", {"1": "GND", "2": "-15V"}, FP_CP6)
part("C3", "C", "100n film", {"1": "+15V", "2": "GND"}, FP_CF)
part("C4", "C", "100n film", {"1": "GND", "2": "-15V"}, FP_CF)
part("TP1", "TP", "+15V", {"1": "+15V"}, FP_TP)
part("TP2", "TP", "GND", {"1": "GND"}, FP_TP)
part("TP3", "TP", "-15V", {"1": "-15V"}, FP_TP)
part("TP4", "TP", "OUT", {"1": "OUT"}, FP_TP)
for i in range(4):
    part(f"H{i + 1}", "H", "MountingHole", {}, FP_H)


# ---- purchasing: manufacturer part numbers (checked active at a distributor with `krb search`) -----------------------
R_CODE = {"10": "10R", "47": "47R", "47.5": "47R5", "68": "68R", "100": "100R", "560": "560R", "680": "680R",
          "1.40k": "1K4", "1.5k": "1K5", "2.2k": "2K2", "2.7k": "2K7", "3.3k": "3K3", "7.5k": "7K5", "13k": "13K",
          "13.0k": "13K", "100k": "100K", "120k": "120K", "330k": "330K"}
MPN = {
    "220u 25V": ("Panasonic", "EEU-FR1E221"), "100u 25V": ("Panasonic", "EEU-FR1E101"),
    "47u 25V": ("Panasonic", "EEU-FR1E470"), "10u 50V": ("Panasonic", "EEU-FR1H100"),
    "2200u 16V": ("Panasonic", "EEU-FR1C222"), "470u 16V": ("Panasonic", "EEU-FR1C471"),
    "47p C0G": ("KEMET", "C315C470J1G5TA"), "100p C0G": ("KEMET", "C315C101J1G5TA"),
    "220p C0G": ("KEMET", "C315C221J1G5TA"), "820p C0G": ("KEMET", "C315C821J1G5TA"),
    "10n film": ("WIMA", "MKS2C021001A00KSSD"), "100n film": ("WIMA", "MKS2C031001A00JSSD"),
    "220n film": ("KEMET", "R82DC3220AA60J"),
    "2N5210": ("Central Semiconductor", "2N5210 PBFREE"), "2N3906": ("onsemi", "2N3906TFR"),
    "2N4401": ("onsemi", "2N4401BU"), "1N4148": ("Vishay", "1N4148-TAP"),
}
for _p in PARTS:
    if _p["kind"] == "R":
        _p["fields"].update(Manufacturer="YAGEO", MPN="MFR-25FBF52-" + R_CODE[_p["value"]])
    elif _p["value"] in MPN:
        _p["fields"].update(Manufacturer=MPN[_p["value"]][0], MPN=MPN[_p["value"]][1])
    elif _p["kind"] in ("J2", "J3"):
        _p["fields"].update(Manufacturer="JST", MPN=f"B{len(_p['pins'])}B-XH-A")


# dielectric in its own field (rule AUD-007 reads it there): keeps the value short on the drawing
for _p in PARTS:
    v = _p["value"].split()
    if len(v) == 2 and v[1] in ("C0G", "film"):
        _p["value"] = v[0]
        _p["fields"]["Dielectric"] = "C0G" if v[1] == "C0G" else "film (PET)"


def spice(vin="AC 1 SIN(0 5m 1k)") -> str:
    """ngspice netlist of the design (power entry as ideal sources; test points and holes left out)."""
    out = ["* discrete RIAA phono preamp (generated from design.py)", "VP +15V 0 15", "VM 0 -15V 15",
           f"VIN SRC 0 DC 0 {vin}", "RS SRC IN 1"]
    for p in PARTS:
        k, pins, ref = p["kind"], p["pins"], p["ref"]
        val = p["value"].split()[0]
        nn = lambda x: "0" if x == "GND" else x
        if k in ("R", "C", "CP"):
            out.append(f"{ref} {nn(pins['1'])} {nn(pins['2'])} {val}")
        elif k == "D":
            out.append(f"{ref} {nn(pins['2'])} {nn(pins['1'])} 1N4148")       # anode, cathode
        elif k in ("NPN", "PNP"):
            out.append(f"{ref} {nn(pins['3'])} {nn(pins['2'])} {nn(pins['1'])} {p['value']}")
    out.append("RLOAD OUT 0 47k")
    return "\n".join(out) + "\n"
