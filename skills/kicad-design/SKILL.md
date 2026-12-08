---
name: kicad-design
description: Rules and workflow for creating or editing KiCad schematics and PCBs (any board - audio, power, MCU/digital, high voltage). Use when drawing or changing a .kicad_sch or .kicad_pcb, placing or routing, choosing footprints, or when the user asks how a board should be laid out.
---

# Designing in KiCad with the rulebook

The rules live in the `kicad-rulebook` package (`krb rules list`, `krb rules show <ID>`, or the MCP tools
`list_rules` / `get_rule`). Each has a level: **required** (must follow), **recommended** (follow unless there is a
reason), **preference** (only if the project's profile turns it on; check `krb.toml`).

## Before touching any file (required)

1. CORE-001: the project is in git with a clean tree. If not, stop and say so.
2. CORE-003: ask the user to close the sheet/board in KiCad; afterwards they close **without saving** and reopen.
3. CORE-004: if the user has edited by hand, never regenerate over it. Diff with git; generate elsewhere and ask.
4. Read `krb.toml` (domains, profile, reference range). If missing, run `krb init` and show the detected domains.

## Working loop

- One block at a time (CORE-002). Schematic first; the PCB comes from it with F8 (CORE-006).
- After every schematic change: ERC (`krb erc`) and `krb check --no-kicad --only core,power`; after every PCB
  change: `krb check` (includes DRC with schematic parity). Fix errors before the next block (CORE-005).
- Re-export the schematic PDF and say which one to open (CORE-009). Look at a render of the board, not only DRC (CORE-010).
- Before a commit, explain what changed and why.

## Rules that are easy to break (read the cards)

- SCH-009 cross-sheet connections need global labels. SCH-011 a wire across pins connects them.
- SCH-019 symbol pin numbers = footprint pads = real part (generic diode on SOT-23!). SCH-020 TO-92 pinouts vary.
- CORE-011 label every net that has a net-class or width rule; unlabelled nets get renamed.
- PWR-001 100 nF at each IC supply pin, at the pin. PWR-005 electrolytic polarity on negative rails. PWR-006 voltage ratings.
- PCB-011 two layers: one side (almost) all ground. PCB-012 no track crosses a plane slot.
- Domain rules: `krb rules list --domain analog-audio|hv-tubes|mcu-digital|mixed-signal`.

## Verify against sources

Pinouts, thresholds and values come from the datasheet or the original manual, cited (CORE-007). Do not guess.
