---
id: CORE-014
domain: core
level: required
title: "ERC at full strength: no check turned off, every exclusion explained"
check: sch
since: 2026-12-08
sources: []
---

## Rule

Do not turn off ERC checks in the project settings. When a report is acceptable, exclude that one marker and write
a comment that says why.

## Why

An ERC that has been turned off reports nothing, and nothing looks the same as a clean result. A check turned off
to silence one false positive stops reporting the real faults of the same kind. An exclusion with no comment
cannot be reviewed later.

## Check

Automatic: `krb check` reads the ERC settings in the .kicad_pro. Turning off any of these checks is an error:
unconnected or undriven pins, pin conflicts, dangling wires and labels, duplicate references, off-grid ends,
library and footprint link problems. An exclusion without a comment is a warning.
