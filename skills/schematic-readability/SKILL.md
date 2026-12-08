---
name: schematic-readability
description: Make a KiCad schematic readable and ERC-clean - no text over wires, symbols or other text, drawing centred on the sheet, notes clear of the circuit, no wire through a symbol, every unused pin flagged. Use when drawing, generating or tidying a .kicad_sch, or when the user says text overlaps or the sheet looks messy.
---

# Readable, ERC-clean schematics

Needs `krb` with the PDF extra (`pipx install "kicad-rulebook[pdf]"`) and KiCad 8 or newer. The layout checks
measure the text on KiCad's own PDF export, so they see what a reader sees. Do not judge overlaps by eye on a
low-resolution render.

## Acceptance test

```sh
krb check <project> --only SCH-004,SCH-005,SCH-026,SCH-027,CORE-014
krb erc <project>
```

Both must come back clean before the sheet is shown to anyone.

| Rule | Asks for |
|---|---|
| SCH-004 | No text over wires, symbols or other text; at least 0.5 mm of clearance. |
| SCH-005 | Drawing inside the frame, clear of the title block and centred in the space above it. |
| SCH-026 | Descriptive notes at least 5 mm from the circuit (10 mm reads better). |
| SCH-027 | No wire passes through a symbol body. |
| SCH-028…031 | ERC: unused pins flagged, pin-type conflicts fixed (not silenced), everything on grid, symbols match the library. |
| CORE-014 | No ERC check turned off; every exclusion carries a comment saying why. |

## How to fix what they find

- Move the reference or value to the free side of its symbol (away from the wires on the pins), not on top of a
  wire. On rotated symbols, check the field angle and justification after the move.
- Make room by widening the block, not by shrinking text.
- Split wires into two-point segments and end them on pins; a wire that runs across a pin connects it (SCH-011).
- Shift the whole drawing to centre it; keep the notes as a separate block above or below with a clear gap.
- After each change re-run the acceptance test, then look at a high-resolution PDF export before handing it over.
