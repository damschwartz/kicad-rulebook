# Rules

One Markdown card per rule, in a folder per domain. Front matter: `id`, `domain`, `level`, `title`, `check`
(what an automatic check reads: `sch`, `pcb`, `bom`), `since`, `sources`. Body: Rule, Why, Alternatives, Check.

| Domain | Covers |
|---|---|
| `core` | Workflow with AI agents and scripts (CORE), schematic (SCH), PCB (PCB) and footprint (FP) rules for any board |
| `power` | Rails, regulators, decoupling, protection, grounds |
| `analog-audio` | Audio signal: grounding, balanced lines, noise, op-amps, audio connectors |
| `hv-tubes` | High voltage and tubes: clearances, heaters, sockets, grounding |
| `mcu-digital` | MCUs and logic: programming, reset, clocks, pull-ups, buses, I/O for hardware control |
| `mixed-signal` | Analogue and digital on one board: placement, returns, clocks |
| `fab-assembly` | BOM, purchasing, fabrication files, JLC, assembly guides, bring-up |

Levels: **required** (on by default), **recommended** (warning, can be turned off), **preference** (off unless a
profile turns it on). Browse with `krb rules list [--domain D] [--level L]`; read one with `krb rules show ID`.
To add one, see [CONTRIBUTING.md](../CONTRIBUTING.md).
