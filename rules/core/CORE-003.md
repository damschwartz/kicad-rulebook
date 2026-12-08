---
id: CORE-003
domain: core
level: required
title: "Close the sheet in KiCad while it is edited outside KiCad"
check: 
since: 2026-12-08
sources: []
---

## Rule

Close the schematic or board in KiCad while an agent or script edits the file. Afterwards close **without saving** and reopen.

## Why

KiCad does not reload files changed on disk. If it saves its stale copy on top, it silently deletes the new work (recoverable only through git).

## Check

Guidance only.
