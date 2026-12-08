---
name: check-project
description: Check a KiCad project against the rulebook (rules, ERC and DRC) and explain each finding with a concrete fix. Use when the user asks to check, lint, run ERC/DRC on, or find mistakes in a .kicad_pro, .kicad_sch or .kicad_pcb.
---

# Check a KiCad project

Needs the `krb` command (`pipx install "kicad-rulebook[pdf]"`) and KiCad 8 or newer. If `krb` is missing, give the
user that line and stop. `krb doctor` says what else is missing (kicad-cli, PyMuPDF).

1. Run `krb check <project> -f md` (default: the current folder). Add `--only <IDs or domains>` when the user
   asks about one area, e.g. `--only SCH-004,SCH-005` or `--only power`.
2. Summarise errors first, then warnings, grouped by rule. For each rule that appears, read its card with
   `krb rules show <ID>` and explain in one or two sentences why it matters on this board.
3. Separate what is certainly wrong from what may be intentional (heuristic checks such as distances).
4. Propose concrete fixes. Do not edit the schematic or board unless the user asks; if they do, follow
   CORE-001…CORE-004 (clean git, KiCad closed, never regenerate over hand edits) and run the check again after.
