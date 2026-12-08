---
name: design-review
description: Review a KiCad design like an experienced engineer - run the automatic checks, read the netlist, apply the rulebook and write a prioritised review with concrete fixes. Use when the user asks to review, audit or sanity-check a schematic or PCB before ordering.
---

# Design review

1. Run `krb check <project> -f md` (or the MCP tool `check_project`). If ERC/DRC cannot run, say so.
2. Get the material: `krb review <project> -o /tmp/review_bundle.md` (or `review_bundle`), which contains the report,
   the netlist and the rules for the board's domains. Read it.
3. Review beyond the automatic checks. From the netlist, look for:
   - supply: every IC powered and decoupled; regulator input/output caps; polarity of electrolytics; ratings vs rails;
   - signal: op-amp feedback and stability parts, outputs driving cables (series R), DC paths for every input,
     floating inputs, pull-ups/downs, reset and boot pins, crystal load caps, I²C pull-ups;
   - protection: reverse polarity, fuses, ESD on connectors, flyback diodes, protection independent of firmware;
   - sanity of values (unit typos such as 4.7M vs 4.7Meg, 100n vs 100u) and of part choices against their datasheets
     (only cite what you checked).
4. Write the review ordered by risk: (1) stops the board working or damages parts, (2) reliability, (3) manufacturing
   and assembly, (4) style. For each: what, where (refs/nets), why, rule id if any, fix.
5. State what you could not verify from files (layout details not in the report, mechanical fit, availability).
6. Do not change files unless asked.
