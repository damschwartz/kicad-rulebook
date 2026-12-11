# Changelog and rule logbook

Newest first. Each rule entry says where the rule came from and why it went in.

## 0.1.0 – 2026-12-08

First public version: 143 rules collected from five projects (studio turntable motor-control cards with an MCU,
a modular Eurocard cutting preamp with an STM32 protection card, a tube equaliser at 300 V, a discrete op-amp
equaliser clone assembled by JLC, and an amplifier kit build), plus two external PCB reviews.

### Tools
- `krb check`: ~35 automatic checks on the netlist and the board, with kicad-cli ERC and DRC (schematic parity)
  in one report; text, Markdown or JSON; exit code for CI.
- `krb bom` (CSV, Mouser, DigiKey), `krb price` / `krb search` (DigiKey v4, Mouser), `krb fab` (Gerbers +
  drill for any board house, every copper layer), `krb jlc` (adds JLC PCBA BOM/CPL), `krb assembly`
  (PDF with real form checkboxes), `krb review`, `krb mcp` (MCP server), Claude Code plugin with seven skills
  (also usable on their own in any agent that reads `SKILL.md` skills).
- `audio-circuit-lab` skill: MM phono and transformer mic pre designed from a brief and measured in ngspice
  (gain, RIAA error, noise, THD by harmonic, clipping), with OPA1612-like and NE5532-like behavioural models and the
  Red Robin discrete op-amp (2520 format) at transistor level, using transistor models written for the project.

### Rules with the incident behind them
- **CORE-011** Name every net that has a rule. A regenerated schematic renamed an unlabelled net; its net-class
  pattern stopped matching and a 2.5 mm power track came out at 0.3 mm, with no warning.
- **SCH-009** Global labels across sheets. Two sheets shared a signal through local labels: two separate nets.
- **SCH-011** A wire drawn across pins connects them. Shorts to +17 V that a drawing-vs-KiCad comparison missed.
- **SCH-019** Symbol pins = footprint pads. A generic diode symbol on a SOT-23 BAT54 left the clamp unconnected.
- **PWR-006** Ratings above the raw rail. A 16 V polyfuse on a ~25 V unregulated rail.
- **MCU-007** Development-board solder bridges. A pin tied by default to the debugger UART, another shorted.
- **MCU-008 / MCU-009** Protection independent of firmware; heartbeat to a safe state.
- **PCB-014** Ground stitching: from an untented 0.8/0.4 grid (looked like a prototype) to an edge band (left a third
  of the plane as islands) to a fine staggered grid of small tented vias.
- **PCB-016** Guard distance for sensitive inputs: an input ran 80 mm parallel to an output at 0.39 mm (≈ 3 pF).
- **AUD-004 / AUD-005** Crosstalk: separating aggressors from high-impedance victims took L/R crosstalk from −37 to
  −59 dB at 10 kHz; a bottom shield pour gave 9–12 dB more.
- **FAB-004** Distributor check before ordering: a 20 000 MOQ, obsolete ICs and substitutes with the wrong value.
- **FAB-005** Mouser CSV quantity first: otherwise a 9 000 € quote.
- **FAB-008** The assembly list skipped parts (0805s, the crystal, a jumper, terminal blocks).
- **HV-010** Shield pin to ground only where the tube has one (pin 9 is the heater centre tap on ECC83/12AX7).

### Schematic readability and ERC
- **SCH-004** (now automatic) No text over text, wires or symbol bodies. The sheets are plotted with kicad-cli and
  each text is measured where KiCad draws it, so the stroke font, justification and rotation are all accounted
  for. A generated schematic looked fine to its generator and had dozens of overlaps on paper.
- **SCH-005** (now recommended and automatic) The drawing is centred, at least 5 mm from the frame and clear of the
  title block. The check reports how far to move it.
- **SCH-026** Notes kept 5 mm clear of the drawing. **SCH-027** No wire through a symbol body.
- **SCH-028 / SCH-029 / SCH-030 / SCH-031** ERC reports grouped under their own rules: no-connect flags,
  pin-type conflicts, the connection grid and library mismatches.
- **CORE-014** ERC at full strength. KiCad does not warn when one of its own checks has been turned off, so this
  check reports any important ERC check disabled in the project, and any exclusion that has no comment.

### Example
- `examples/riaa-preamp`: a discrete RIAA phono preamp, used to show the workflow. One file defines the circuit,
  and both the KiCad schematic and the ngspice simulation are generated from it. The schematic's netlist is checked
  against that file (SCH-024). Every part has an MPN, and `krb price` checked them. While the example was being
  built, the price check found a capacitor whose lead pitch did not match its footprint (FAB-004).
- Domain detection: words in the schematic title and notes ("phono", "RIAA", "audio", ...) now turn on
  analog-audio. Before, a discrete audio circuit with no op-amps or audio connectors was not detected as audio.
- Mouser client: an API error, such as an invalid key, is now reported instead of showing as "not found", and it is
  not cached.

### New in the curation
- FP-008 (every symbol has a footprint), MCU-016 (reset), MCU-018 (I²C pull-ups), MCU-020 (I/O to connectors).
