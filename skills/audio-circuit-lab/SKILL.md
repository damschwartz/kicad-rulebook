---
name: audio-circuit-lab
description: Design an analog audio stage from a short brief and measure it in ngspice - MM phono preamp (RIAA) or transformer mic preamp, with an IC op-amp or the Red Robin discrete op-amp (2520 format). Picks the topology, calculates standard part values, simulates gain, frequency response, RIAA error, noise (EIN, S/N), THD by harmonic, clipping point and supply current, and compares amplifiers side by side with a plot. Use when the user wants to design, size, compare or sanity-check a phono stage, mic preamp or discrete op-amp circuit, or asks "which op-amp" for one.
license: MIT
compatibility: Needs Python 3.8+ and ngspice (brew install ngspice / apt install ngspice). matplotlib is optional (for the plot).
metadata:
  author: Damián Schwartz (damschwartz)
  version: "0.1.0"
  homepage: https://github.com/damschwartz/kicad-rulebook
---

# Audio circuit lab

Turn a brief ("MM phono, 40 dB, ±15 V", "mic pre, 60 dB, phantom, 2520 module") into a circuit with real part
values and simulated numbers. The circuits come from a small catalogue of topologies that have been simulated and
checked; do not invent new ones and present them as checked.

## 1. Pin down the brief

Ask only for what is missing and matters:

- **Phono:** cartridge type (MM only for now; for MC say it is not in the catalogue yet), gain at 1 kHz
  (35–45 dB is typical for MM), load (47 kΩ, 100–200 pF including the cable), supply.
- **Mic pre:** maximum gain (50–60 dB typical), phantom power, transformer or not (this catalogue is
  transformer-coupled; for a transformerless design say so), supply.
- **Amplifier:** an IC (OPA1612-like, NE5532-like) or the Red Robin discrete op-amp (2520 module). If the user
  has no preference, run `--compare` and let the numbers speak.

## 2. Run the lab

`scripts/lab.py` is in this skill's folder. Check `ngspice` is installed first (`ngspice -v`); if not, give the
install line for the user's system and stop.

```sh
python scripts/lab.py list                                     # topologies and amplifier models
python scripts/lab.py phono  --gain 40 --compare               # RIAA, all amps
python scripts/lab.py micpre --gain 55 --ratio 4 --amp redrobin
python scripts/lab.py phono  --help                            # every option (load, cable C, cartridge, caps...)
```

It writes to `lab-out/<topology>-<amp>/`: `report.md` (results table, parts list, limits), `response.png`,
`results.json`, and `circuit.cir` with its model files, which runs as is in ngspice and imports into LTspice or
KiCad's simulator. A full `--compare` takes 10–30 s.

## 3. Read the results to the user

Lead with what answers the brief, then the trade-offs. Useful anchors:

- **Phono:** RIAA error within ±0.1 dB from 20 Hz to 20 kHz is good; S/N re 5 mV above ~70 dB unweighted is good
  for MM; overload at 1 kHz above ~80 mV (24 dB) is comfortable.
- **Mic pre:** EIN with a 150 Ω source has a floor of −130.8 dBu (20 Hz–20 kHz); NF under ~4 dB is very good.
  Max output above +20 dBu is console class.
- **Red Robin vs ICs:** it is transistor-level, so its THD and harmonic mix (H2 dominant, by design) are real
  simulated figures. The IC models are behavioural: their THD is not modelled (they show clipping and slew only).
  Say this whenever you compare distortion.
- **When the report flags something, explain it and rerun with the fix it suggests.** Examples: a low-frequency RIAA
  error from too much gain in stage 1 (`--stage1`), or a mic pre whose bandwidth falls below 20 kHz because the
  discrete op-amp runs above ~40 dB in one stage (a higher ratio, `--ratio 4`, for the same total gain; two gain
  stages beyond ~52 dB).

Show the plot. Give the parts list with tolerances (1 % resistors, 1–2 % film or C0G in the RIAA network).

## 4. Be honest about the limits

Simulated, not measured. Part values are ideal; tolerances move the RIAA curve. The transformer is a linear model.
The IC models are not the makers' models. Point to building and measuring before trusting the last decibel.

## 5. Next steps

- Hand the netlist and the parts list to KiCad: the `kicad-rulebook` project (same author) has the schematic,
  readability, ERC, BOM, pricing, Gerber and assembly-guide side: https://github.com/damschwartz/kicad-rulebook
- The Red Robin model is in `models/redrobin.lib` (2520 pin order: +IN, −IN, OUT, −V, GND, +V).
