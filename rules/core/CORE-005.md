---
id: CORE-005
domain: core
level: required
title: "ERC after every schematic change, DRC with schematic parity after every PCB change"
check: sch/pcb
since: 2026-12-08
sources: []
---

## Rule

Run `kicad-cli sch erc` after each schematic change and `kicad-cli pcb drc --schematic-parity` after each PCB change; summarise errors and warnings before moving on.

## Why

Errors are cheap to fix right after the change that caused them. Parity catches a board that no longer matches its schematic (missing or extra footprints, net conflicts).

## Check

Automatic: `krb check` (sch/pcb).
