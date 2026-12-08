---
id: CORE-004
domain: core
level: required
title: "Never regenerate over hand edits"
check: 
since: 2026-12-08
sources: ["three projects"]
---

## Rule

When a person has edited a sheet or board in KiCad, never regenerate it in place. Diff against git, keep their changes, generate into a separate folder and ask.

## Why

Generators do not know about manual fixes; regenerating over them throws away work that was often the result of careful judgement (routing, placement, labels).

## Check

Guidance only.
