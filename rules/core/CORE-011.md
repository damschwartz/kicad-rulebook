---
id: CORE-011
domain: core
level: required
title: "Name every net that has its own rule"
check: sch/pcb
since: 2026-12-08
sources: []
---

## Rule

Any net with a net class, width or clearance rule gets a label. Scripts that apply rules by net name must fail loudly when the name is not found.

## Why

Unlabelled nets are renamed by KiCad when the schematic changes (`/CSW/AMP_OUT` became `Net-(Q1-D)`). The net-class assignment silently stopped matching and a 2.5 mm power track was routed at 0.3 mm. `krb` reports net-class patterns that match no net.

## Check

Automatic: `krb check` (sch/pcb).
