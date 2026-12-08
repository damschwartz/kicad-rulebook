---
description: Check a KiCad project against the rulebook (rules + ERC + DRC) and explain the findings
argument-hint: "[project path] [--only RULES]"
---

Run `krb check $ARGUMENTS -f md` (default project: the current folder). If `krb` is not installed, tell the user
how (`pipx install "kicad-rulebook[pdf]"`) and stop.

Then:
1. Summarise errors first, then warnings, grouped by rule. For each rule that appears, read its card with
   `krb rules show <ID>` and explain in one or two sentences why it matters on this board.
2. Separate what is certainly wrong from what may be intentional (heuristic checks such as distances).
3. Propose concrete fixes. Do not edit the schematic or board unless the user asks, and follow the workflow rules
   CORE-001…CORE-004 if they do (clean git, KiCad closed, never regenerate over hand edits).
