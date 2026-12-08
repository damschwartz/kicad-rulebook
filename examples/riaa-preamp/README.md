# Example: discrete RIAA phono preamp

A one-channel moving-magnet phono preamp built from discrete transistors, used to show the kicad-rulebook workflow on
a real circuit: a design file, a simulation and a schematic all built from one source, then checked, priced and
reviewed with `krb`.

![Schematic](riaa-preamp.png)

## Circuit

Each of the two stages is the same three-transistor amplifier:

- **Q1** (2N5210, low noise): input transistor.
- **Q2** (2N3906): gain stage, with a Miller capacitor (C106) and a load bootstrapped from the output (R108, R109,
  C107).
- **Q3** (2N4401): emitter follower.
- **Q4** (2N4401): current sink (about 10 mA, set by D101, D102 and R111) that pulls the follower down.
- **Feedback:** series-shunt, from the output back to the Q1 emitter.

| | |
|---|---|
| Stage 1 | Has the 3180 µs and 318 µs RIAA time constants in its feedback network (R112, R113, C108). The input loads the cartridge with 47 kΩ and 100 pF. |
| 75 µs | Passive: R116 into C111 + C112. The 77 kΩ bias network of stage 2 counts as part of the resistance. |
| Stage 2 | Flat gain ×5.7 (+15 dB); output through C210 and R216 (100 Ω). |
| Supplies | ±15 V regulated, with a 47 Ω / 220 µF filter per stage and per rail. |

Simulated with ngspice (`python tools/sim.py`):

| | |
|---|---|
| Gain at 1 kHz | 43.3 dB (5 mV in → 0.73 V out) |
| RIAA error, 20 Hz–20 kHz | +0.03 / −0.09 dB |
| THD, 5 mV at 1 kHz | 0.005 % |
| Supply current | 22 mA per rail |

The accuracy of the RIAA curve depends on C108, C111, C112 and R112, R113, R116. Use 1 % resistors, and 2 % film
or C0G capacitors, or match the parts you have. The dielectric of each small capacitor is given in its `Dielectric`
field (rule AUD-007), which keeps the values on the drawing short.

## Files

| File | |
|---|---|
| `tools/design.py` | The one source: every part with its value, pins to nets, footprint and manufacturer part number. |
| `tools/drawing.py` | Where each symbol goes on the sheet, and the wires. |
| `tools/gen_sch.py` | Writes `riaa-preamp.kicad_sch` with the standard KiCad symbols. It places each reference and value against the outline of its symbol, and centres the drawing on the sheet. Then it checks the result. KiCad's exported netlist must have the same nets as `design.py` (SCH-024). It also runs the same `krb` checks a user would run: ERC, no text overlaps, the drawing centred, notes clear (SCH-004, SCH-005, SCH-026, SCH-027). |
| `tools/sim.py`, `tools/models.lib` | Build the ngspice netlist from `design.py` and run the simulation. |
| `krb.toml` | kicad-rulebook settings, as written by `krb init`. |

There is no board yet. This example covers the schematic-side checks, the BOM and the prices. The board-side
checks run once a `riaa-preamp.kicad_pcb` exists, and so do `krb fab`, `krb jlc` and the assembly guide.

## Try it

```sh
cd examples/riaa-preamp
krb check                 # rules + ERC: 0 errors, 0 warnings
krb bom -f mouser -n 2    # BOM for two boards (stereo), Mouser upload format
krb price -n 2            # stock, price, lifecycle status, MOQ and package (needs API keys)
krb review                # pack for an LLM design review
```

`krb price` earned its place while this example was being made. It flagged a 470 µF capacitor whose lead pitch was
3.5 mm while the footprint was 5 mm. It also flagged a film capacitor sold only in reels of 10 000. Both were fixed
before the first commit.

To regenerate the schematic after changing `design.py` or `drawing.py` (this needs KiCad 8 or later):

```sh
python tools/gen_sch.py   # writes the schematic and compares its netlist with design.py
python tools/sim.py       # needs ngspice
```

## Origin

The amplifier is a classic topology. It is a common two-stage arrangement: an NPN input, a PNP gain stage and a
current-sink output, as in many studio and broadcast preamps. The RIAA network is split between the stage-1
feedback and a passive 75 µs pole, and was designed for this example.
