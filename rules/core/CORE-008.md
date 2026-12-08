---
id: CORE-008
domain: core
level: required
title: "Re-drawing a schematic must not change its netlist"
check: sch
since: 2026-12-08
sources: []
---

## Rule

When moving, tidying or re-drawing a schematic, export the netlist before and after; they must be identical.

## Why

Cosmetic edits are where accidental connections and disconnections happen (see SCH-011).

## Check

Could be checked from the sch but is not automated yet: contributions welcome (see CONTRIBUTING.md).
