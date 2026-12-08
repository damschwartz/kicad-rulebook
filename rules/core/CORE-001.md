---
id: CORE-001
domain: core
level: required
title: "Start from a clean git commit"
check: 
since: 2026-12-08
sources: []
---

## Rule

Before an agent (or a script) edits a schematic or board, the project is in git with a clean working tree. If it is not, stop and say so.

## Why

Every regeneration and every edit has to be reversible. Recovering a board that KiCad or a script overwrote is trivial with git and nearly impossible without it.

## Check

Guidance only.
