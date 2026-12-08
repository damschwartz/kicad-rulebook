---
name: assembly-guide
description: Generate a printable PDF assembly guide for a KiCad board - parts list in assembly order with resistor colour codes and clickable checkboxes, plus a map of the board with polarity and pin-1 marks. Use when the user is about to hand-solder a board or asks for an assembly/build sheet.
---

# Assembly guide

1. Ask (or read from `krb.toml` `[assembly]`) the assembler's language (`en`/`es`), the number of boards and any
   per-part notes (e.g. "0.1 %: measure before soldering", "+ to ground on this negative rail").
2. Run `krb assembly <project> --lang <xx> -n <boards>`. It writes `Assembly_<name>.pdf` next to the project.
3. If it reports parts on the board missing from the list (FAB-008), fix the BOM flags (exclude_from_bom, DNP)
   or the schematic and run again: the list must not skip parts.
4. Open the PDF and check the map: polarity (+), cathodes (K), pin 1 (■) and that values are readable. Mention
   parts that need care: TO-92 pinout of the bought part (SCH-020), electrolytics on negative rails (PWR-005),
   socket vs direct soldering (FP-005).
5. The checkboxes are real PDF form fields: they can be ticked in Preview, Acrobat or a browser and saved, and
   they still print as empty squares.
