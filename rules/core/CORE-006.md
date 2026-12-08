---
id: CORE-006
domain: core
level: required
title: "Schematic first; the board comes from the schematic"
check: 
since: 2026-12-08
sources: []
---

## Rule

Draw and check the schematic first. The PCB is created from it (Update PCB from Schematic, F8). A board initialisation script runs once, never again.

## Why

A board edited independently from its schematic drifts; parity errors then hide real mistakes.

## Check

Guidance only.
