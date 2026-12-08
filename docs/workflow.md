# Workflow: schematic → PCB → BOM → purchase → fab → assembly

The rule ids in brackets point to `rules/`; `krb rules show <ID>` prints any of them.

## 0. Set up

```sh
git init && git add -A && git commit -m "start"      # CORE-001
krb init                                             # krb.toml with the detected domains
```

Edit `krb.toml`: domains, profile (preferences), reference range for clones, high-voltage nets.
Copy `templates/CLAUDE.md` into the project if you work with Claude Code.

## 1. Schematic

- Wires, signal left to right, labels only between blocks (SCH-001, SCH-002). Global labels across sheets (SCH-009).
- PWR_FLAG on every rail that enters through a connector (SCH-012). 100 nF per IC supply pin (PWR-001).
- Pinouts from the datasheet of the exact part (SCH-019, SCH-020, CORE-007).
- After each block: `krb check --only core,power` and ERC (CORE-005). Re-export the PDF (CORE-009).

## 2. PCB

- Update from schematic (F8). Outline and connectors first, then place block by block (PCB-001).
- Two layers: one side (almost) all ground (PCB-011); no track over a slot (PCB-012).
- Decoupling at the pins, crystal at the MCU, analogue away from clocks (PWR-001, MCU-001, AUD-001).
- After each step: `krb check` (DRC with schematic parity included) and a visual check (CORE-010).

## 3. BOM and purchase

```sh
krb bom -o bom.csv                     # review values and footprints
krb price -n 5                         # stock, lifecycle, MOQ, pitch (FAB-004)
krb bom -f mouser -n 5 -o mouser.csv   # quantity first (FAB-005)
```

Setup of the APIs: [purchasing-apis.md](purchasing-apis.md).

## 4. Fabrication

```sh
krb fab --pos                          # Gerbers + drill zip for any board house, pick-and-place (FAB-001)
krb jlc                                # for JLC assembly: the same zip + BOM and CPL in JLC's format (FAB-003)
```

Open the zip in a Gerber viewer (KiCad's GerbView or the fab's own) and check every layer is there. Print the board
1:1 and try it against the real mechanics before ordering (FAB-011). For JLC assembly, check every part's rotation in
their preview.

## 5. Assembly and bring-up

```sh
krb assembly --lang en -n 2            # PDF: checklist with checkboxes + board map (FAB-007, FAB-014)
```

Before soldering: pinouts of the parts received, polarities, shorts between rails (FAB-010). Bring-up from the
safest step to the riskiest, with a current-limited supply (FAB-009).

## 6. Logbook

When a board teaches something, add the rule (CONTRIBUTING.md) and a line to CHANGELOG.md.
